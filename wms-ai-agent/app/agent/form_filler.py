from __future__ import annotations

import json
import logging
import os
import re
import threading
from pathlib import Path
from typing import Any, Mapping

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

from .ollama_client import message_content

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_CONFIG_PATH = _PROJECT_ROOT / "config" / "form_definitions.yaml"
_logger = logging.getLogger(__name__)
_CACHE: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
_LOCK = threading.Lock()


def load_config() -> dict[str, Any]:
    stamp = (0, 0)
    try:
        stat = _CONFIG_PATH.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        return {}
    with _LOCK:
        cached = _CACHE.get(str(_CONFIG_PATH))
        if cached and cached[0] == stamp:
            return cached[1]
    try:
        data = yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8")) if yaml else None
    except Exception as exc:
        _logger.warning("表单配置加载失败: %s", exc)
        return {}
    if not isinstance(data, dict):
        return {}
    with _LOCK:
        _CACHE[str(_CONFIG_PATH)] = (stamp, data)
    return data


def list_forms() -> list[dict[str, str]]:
    cfg = load_config()
    return [
        {"key": key, "title": form.get("title", key), "hints": form.get("intent_hints", [])}
        for key, form in (cfg.get("forms") or {}).items()
    ]


def _normalize(value: Any) -> str:
    return str(value).strip() if value is not None else ""


_MAINTENANCE_INTENT_RE = re.compile(
    r"(设备维护|维护记录|维护单|报修|维护标题|维护类型|处理方案|执行保养|完成保养)"
)
_DEVICE_PROFILE_INTENT_RE = re.compile(
    r"(设备档案|设备编码|设备名称|设备类型|保养周期|设备IP|端口|协议类型|修改设备|更新设备|编辑设备)"
)
# 波次配置与作业策略字段高度相似（都有策略编码/策略名称/优先级/仓库），
# 必须用实体专属词做前置区分，否则 14B 会把「修改波次配置」误判成「作业策略」。
_WAVE_CONFIG_INTENT_RE = re.compile(
    r"(波次配置|波次策略配置|波次策略|新建波次配置|新增波次配置|修改波次配置|编辑波次配置|更新波次配置)"
)
_STRATEGY_INTENT_RE = re.compile(
    r"(作业策略|分配规则|策略类型|新建策略|新增策略|修改策略|编辑策略|更新策略|填一个策略)"
)
# 表单改写/模糊表述消歧：凡同时出现「波次」与「策略/配置」，一律归 wave_strategy_config，
# 不交给 14B 自由分类，避免与作业策略表单分叉。
_WAVE_STRATEGY_DISAMBIG_RE = re.compile(
    r"(波次|分波|巷道|堆垛机).*(策略|配置|规则)|(策略|配置|规则).*(波次|分波|巷道|堆垛机)"
)
_FORM_ACTION_RE = re.compile(r"(新建|新增|填写|填一个|录入|修改|更改|改一下|改下|编辑|更新|调整|配置)")


def form_candidates(question: str, forms: Mapping[str, Any]) -> list[tuple[str, int]]:
    """按 intent_hints 命中长度给出闭集表单候选（用于消歧与 few-shot 注入）。"""
    text = str(question or "")
    scored: dict[str, int] = {}
    for key, form in forms.items():
        hits = [len(str(h)) for h in (form.get("intent_hints") or []) if h and str(h) in text]
        if hits:
            scored[key] = max(hits)
    return sorted(scored.items(), key=lambda item: item[1], reverse=True)


def disambiguate_form(question: str, forms: Mapping[str, Any]) -> str | None:
    """正则与 LLM 路径共享的确定性消歧，保证同一意图只落到同一表单。

    复用 intent_router 的语义不变性归一化与注入检测；命中注入即返回 None（需人工澄清），
    禁止闭集消歧「消化」注入文本并强行选表。
    """
    from .intent_router import normalize_for_injection_check, suspects_injection

    text = normalize_for_injection_check(question)
    if suspects_injection(text):
        return None
    if _MAINTENANCE_INTENT_RE.search(text) and not re.search(
        r"(设备档案|保养周期|设备IP|协议类型)", text, re.IGNORECASE
    ):
        return "device_maintenance" if "device_maintenance" in forms else None
    if _DEVICE_PROFILE_INTENT_RE.search(text):
        return "device" if "device" in forms else None
    if _WAVE_CONFIG_INTENT_RE.search(text) or (
        _WAVE_STRATEGY_DISAMBIG_RE.search(text) and _FORM_ACTION_RE.search(text)
    ):
        return "wave_strategy_config" if "wave_strategy_config" in forms else None
    if _STRATEGY_INTENT_RE.search(text):
        return "strategy" if "strategy" in forms else None
    return None


async def detect_form(question: str, client: Any) -> str | None:
    cfg = load_config()
    forms = cfg.get("forms") or {}
    if not forms:
        return None
    from .intent_router import normalize_for_injection_check, suspects_injection

    text = normalize_for_injection_check(question)
    # 注入文本不得进入正则消歧、候选打分或 LLM 选表，一律交人工澄清。
    if suspects_injection(text):
        return None
    deterministic = disambiguate_form(text, forms)
    if deterministic:
        return deterministic
    candidates = form_candidates(text, forms)
    lines = []
    for key, form in forms.items():
        hints = "、".join(str(h) for h in (form.get("intent_hints") or [])[:6])
        lines.append(f"- {key}（{form.get('title', key)}）：{hints}")
    candidate_note = (
        "候选消歧提示（按语义匹配度）：" + "、".join(key for key, _ in candidates[:3])
        if candidates else "候选消歧提示：无明确候选，须严格按表单职责判断或输出 none"
    )
    prompt = (
        "你是意图分类器。判断用户是否想「新建/填写/修改一张业务表单」（如入库单、出库单、移库单、物料档案等）。\n"
        "可选表单（闭集，只能从中选一个 key 或 none）：\n" + "\n".join(lines) + "\n"
        + candidate_note + "\n"
        "规则：只有用户明确表达要新建/录入/填写/修改某张单据时才归类；单纯查询（查库存、看建议、问预测、问有哪些）一律输出 none。\n"
        "涉及「波次配置/波次策略配置」时必须输出 wave_strategy_config，不得输出 strategy；"
        "涉及「作业策略/分配规则」时才输出 strategy。\n"
        "只输出表单 key 或 none，不要解释。\n"
        f"用户说：{question}\n输出："
    )
    try:
        response = await client.chat(
            [{"role": "user", "content": prompt}], options={"temperature": 0}
        )
        answer = _normalize(message_content(response)).strip().strip("`\"'。").lower()
    except Exception as exc:
        _logger.warning("表单意图识别失败: %s", exc)
        return None
    if answer in forms:
        # LLM 输出与确定性消歧冲突时，以实体专属消歧为准，避免表单分叉。
        llm_disambig = disambiguate_form(f"{text} {answer}", forms)
        return llm_disambig or answer

    hint_pairs = [
        (str(hint), key)
        for key, form in forms.items()
        for hint in (form.get("intent_hints") or [])
    ]
    hint_pairs.sort(key=lambda item: len(item[0]), reverse=True)
    for hint, key in hint_pairs:
        if hint and hint in question:
            return key
    return None



_UPDATE_RE = re.compile(r"(修改|更改|改一下|改下|编辑|更新|调整|变更为|改成|改为)")


def detect_form_mode(question: str) -> str:
    text = str(question or "")
    if _UPDATE_RE.search(text) and not re.search(r"(新建|新增|填一|我要建|创建)", text):
        return "update"
    return "create"



_CODE_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]*(?:[-_][A-Z0-9]+)+|[A-Za-z]+\d+)(?![A-Za-z0-9])"
)

_PLAIN_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)*)(?![A-Za-z0-9])"
)
_LABEL_TOKEN_RE = re.compile(
    r"(?:编码|编号|代码|code)\s*[:：是为]?\s*([A-Za-z0-9][A-Za-z0-9_-]{1,40})",
    re.IGNORECASE,
)
_KEYWORD_STOPWORDS = {
    "ai", "id", "code", "no", "name", "the", "and", "for",
    "update", "edit", "modify", "change", "set", "to",
}


def extract_update_keyword(question: str, client: Any) -> str:
    text = str(question or "")

    labelled = _LABEL_TOKEN_RE.search(text)
    if labelled:
        return labelled.group(1)

    # 中文名称定位：客户常用「策略名称是XXX」「名称叫XXX」指定要修改的记录。
    # 不取「编码」是因为编码常被说成枚举显示名（如「先进先出」= WAVE_FIFO），无法定位。
    cn_named = re.search(
        r"(?:名称|单号|标题)\s*[:：]?\s*(?:是|叫|为)\s*"
        r"([A-Za-z0-9\u4e00-\u9fff][\u4e00-\u9fffA-Za-z0-9_-]{1,40})",
        text,
    )
    if cn_named:
        return cn_named.group(1).strip()

    token = _CODE_TOKEN_RE.search(text)
    if token:
        return token.group(1)

    quoted = re.search(r"[「『\"']([^」』\"']{2,30})[」』\"']", text)
    if quoted:
        return quoted.group(1)

    for candidate in _PLAIN_TOKEN_RE.findall(text):
        if candidate.lower() not in _KEYWORD_STOPWORDS:
            return candidate

    prompt = (
        "从用户这句话里找出要修改的那条记录的编码或名称，只输出这个关键词本身，不要解释。\n"
        f"用户说：{text}\n关键词："
    )
    try:
        response = client.chat(
            [{"role": "user", "content": prompt}], options={"temperature": 0}
        )
        return _normalize(message_content(response)).strip('`"\'。，,')[:50]
    except Exception:
        return ""


def _field_value_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return True


def build_form_state(
    form_key: str,
    collected: dict[str, Any],
    message: str | None = None,
    mode: str = "create",
) -> dict[str, Any]:
    cfg = load_config()
    form = (cfg.get("forms") or {}).get(form_key)
    if not form:
        return {"error": f"未知表单：{form_key}"}
    support_key = "update_supported" if mode == "update" else "create_supported"
    hint_key = "update_hint" if mode == "update" else "create_hint"
    if form.get(support_key) is False:
        return {"error": str(form.get(hint_key) or f"{form.get('title', form_key)}不支持此操作。")}
    settings = cfg.get("settings") or {}
    max_missing = 3
    try:
        max_missing = max(1, int(settings.get("max_missing_per_turn", 3)))
    except (TypeError, ValueError):
        max_missing = 3

    fields = form.get("fields") or []
    values: dict[str, Any] = {}
    missing: list[dict[str, str]] = []


    if mode == "update" and collected.get("Id") not in (None, ""):
        values["Id"] = collected["Id"]

    for field in fields:
        key = field.get("key")
        if not key:
            continue
        val = collected.get(key)
        if not _field_value_present(val) and field.get("default") is not None:
            val = field.get("default")
        if _field_value_present(val):
            values[key] = val
        elif field.get("required"):
            missing.append({
                "key": key,
                "label": field.get("label", key),
                "prompt": field.get("prompt", f"请提供{field.get('label', key)}？"),
                "type": field.get("type", "text"),
                "lookup": field.get("lookup"),
                "options": field.get("options"),
            })

    ready = len(missing) == 0
    question = ""
    action = "修改" if mode == "update" else "填写"
    if not ready:

        ask = missing[:max_missing]
        question = "好的，我来帮您" + action + str(form.get("title", form_key)) + "。还差这些信息：\n" + "\n".join(
            f"{i + 1}. {item['prompt']}" for i, item in enumerate(ask)
        )
        if len(missing) > max_missing:
            question += f"\n（还有 {len(missing) - max_missing} 项稍后再问）"


    wms_api = form.get("wms_api")
    if mode == "update":
        add_api = str(wms_api or "")
        if add_api.endswith(".add"):
            wms_api = add_api[:-4] + ".update"
        elif add_api.endswith(".generateCodes"):

            return {"error": f"{form.get('title', form_key)}由系统生成，不支持修改。"}

    return {
        "form_key": form_key,
        "title": form.get("title", form_key),
        "mode": mode,
        "wms_api": wms_api,
        "confirm_mode": settings.get("confirm_mode", "preview_only"),
        "fields": fields,
        "values": values,
        "missing": missing,
        "ready": ready,
        "question": question,
    }


EXTRACT_PROMPT = (
    "你是表单字段抽取器。只从用户这句话里抽取明确给出的字段值，输出 JSON 对象。\n"
    "规则：\n"
    "- 只填用户明确说出的字段，没说的不要编造、不要猜测；\n"
    "- 所有名称以 Id 结尾的字段和 lookup 类型字段，只允许抽取用户明确给出的真实 ID、编码或下拉选项名称；"
    "普通商品名、型号、描述都不能填进 ID 字段；\n"
    "- 用户没有明确说分类、仓库、库区、库位、容器、设备、物料时，lookup 字段必须留空；\n"
    "- 单独的“编号是XXX”是含糊指代，除非明确写“容器编号/库位编号/物料编码”，否则不能填进任何 Id 字段；\n"
    "- 物料档案的 Name、Code、Spec：中文商品名填 Name，型号（如 IPHONE）填 Spec，只有用户明确说编码时才填 Code；\n"
    "- 数字只用阿拉伯数字，不要自己换算单位；\n"
    "- 数量/编码逐字照抄；\n"
    "- 明细数组每一行只能使用 item_fields 里的 key，禁止使用中文标签作为 key；number 类型必须输出数字，不能输出字符串；\n"
    "- 输出格式：{\"字段key\": 值}，没有可抽取字段时输出 {}。\n"
    "字段定义：{fields}\n"
    "用户说：{message}\n"
    "只输出 JSON："
)




_MATERIAL_LABEL_RE = re.compile(
    r"(?:物料|料号|sku|编码)\s*[:：为]?\s*([A-Za-z0-9\u4e00-\u9fa5][A-Za-z0-9\u4e00-\u9fa5\-_]{1,30})",
    re.IGNORECASE,
)
_SKU_TOKEN_RE = re.compile(r"\b([A-Z][A-Z0-9]*(?:[-_][A-Z0-9]+)+)\b")
_QTY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:个|件|箱|托盘|托|pcs|PCS)?")
_WAREHOUSE_NO_RE = re.compile(r"(?:仓库|库位|库区|巷道)\s*\d+")


def _extract_detail_rows(field: dict[str, Any], message: str) -> list[dict[str, Any]]:
    item_fields = field.get("item_fields") or []
    if not item_fields:
        return []


    location_field = next((f for f in item_fields if f.get("key") == "LocationId"), None)
    target_field = next((f for f in item_fields if f.get("key") == "TargetLocationId"), None)
    if location_field and target_field:
        text = str(message or "")
        token = r"([A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)+)"
        match = re.search(token + r"\s*(?:移到|移动到|至|到|->|>)\s*" + token, text)
        if not match:
            match = re.search(r"从\s*" + token + r".*?到\s*" + token, text)
        if match:
            row: dict[str, Any] = {}
            for item in item_fields:
                row[item.get("key")] = item.get("default", "")
            row[location_field["key"]] = match.group(1)
            row[target_field["key"]] = match.group(2)
            return [row]

    code_field = next(
        (
            f for f in item_fields
            if f.get("lookup") == "sku"
            or str(f.get("key", "")).lower() in {"skucode", "sku", "code", "materialcode"}
        ),
        None,
    )
    qty_field = next(
        (f for f in item_fields if f.get("type") == "number"), None
    )
    if not code_field or not qty_field:
        return []


    text = _WAREHOUSE_NO_RE.sub("", str(message or ""))
    match = _MATERIAL_LABEL_RE.search(text)
    code = match.group(1) if match else None
    if not code:
        token = _SKU_TOKEN_RE.search(text)
        code = token.group(1) if token else None
    if not code:
        return []

    tail = text[match.end():] if match else text
    qty = _QTY_RE.search(tail) or _QTY_RE.search(text)
    if not qty:
        return []

    row: dict[str, Any] = {}
    for item in item_fields:
        row[item.get("key")] = item.get("default", "")
    row[code_field["key"]] = code
    raw_qty = qty.group(1)
    row[qty_field["key"]] = float(raw_qty) if "." in raw_qty else int(raw_qty)
    return [row]


_CN_NUM_MAP = {
    "一": "1", "二": "2", "三": "3", "四": "4", "五": "5",
    "六": "6", "七": "7", "八": "8", "九": "9", "十": "10",
}
_WAREHOUSE_TOKEN = r"([0-9]+|[一二三四五六七八九十]+)"


def _extract_warehouse_fields(
    form: dict[str, Any], message: str, result: dict[str, Any]
) -> None:
    text = str(message or "")
    for field in form.get("fields") or []:
        key = field.get("key")
        if field.get("lookup") != "warehouse" or not key or result.get(key):
            continue
        if key == "SourceWarehouseId":
            pattern = r"(?:从|源|移出)\s*仓库\s*" + _WAREHOUSE_TOKEN
        elif key == "TargetWarehouseId":
            pattern = r"(?:到|至|目标|移入)\s*仓库\s*" + _WAREHOUSE_TOKEN
        else:
            pattern = r"仓库\s*" + _WAREHOUSE_TOKEN
        match = re.search(pattern, text)
        if not match:
            continue
        token = _CN_NUM_MAP.get(match.group(1), match.group(1))
        result[key] = f"仓库{token}" if token.isdigit() else token


_EXPLICIT_CONNECTOR = r"(?:是|叫|为|改成|改为|更改为|修改为|调整为|更新为|[:：])"
_EXPLICIT_CODE_RE = re.compile(
    r"(?:物料编码|料号|编码|编号|代码|code)\s*" + _EXPLICIT_CONNECTOR + r"?\s*([A-Za-z0-9][A-Za-z0-9._-]{1,40})",
    re.IGNORECASE,
)
_EXPLICIT_NAME_RE = re.compile(
    r"(?:物料名称|品名|名称)\s*"
    + _EXPLICIT_CONNECTOR
    + r"?\s*([A-Za-z0-9\u4e00-\u9fff][\u4e00-\u9fffA-Za-z0-9._-]{1,40})"
)
_EXPLICIT_SPEC_RE = re.compile(
    r"(?:规格型号|规格|型号|spec)\s*" + _EXPLICIT_CONNECTOR + r"?\s*([A-Za-z0-9][A-Za-z0-9._-]{1,40})",
    re.IGNORECASE,
)
_CN_TOKEN_RE = re.compile(r"[\u4e00-\u9fff][\u4e00-\u9fffA-Za-z0-9]{1,30}")
_LATIN_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9._-]*")
_ITEM_STOPWORDS = {
    "ai", "sku", "code", "name", "spec", "add", "new", "create",
    "item", "material", "iphone",
}
_NAME_INTENT_WORDS = (
    "新增", "新建", "创建", "填写", "添加", "我要", "物料", "一个", "一台", "一张",
    "分类", "类别", "选择", "选", "改成", "改为", "设置", "录入", "补充",
)


def _is_ascii_code(value: Any) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", str(value).strip()))


def _extract_item_sku_fields(form_key: str, message: str, result: dict[str, Any]) -> None:
    if form_key != "item_sku":
        return
    text = str(message or "")
    explicit_code = _EXPLICIT_CODE_RE.search(text)
    explicit_name = _EXPLICIT_NAME_RE.search(text)
    explicit_spec = _EXPLICIT_SPEC_RE.search(text)
    category_reply = not explicit_name and bool(re.search(r"(分类|类别)", text))
    if category_reply or (_field_value_present(result.get("CategoryId")) and not explicit_name):
        if not explicit_code:
            result.pop("Code", None)
        if not explicit_name:
            result.pop("Name", None)
        if not explicit_spec:
            result.pop("Spec", None)

    if explicit_code:
        result["Code"] = explicit_code.group(1)
    else:
        current_code = result.get("Code")
        if _field_value_present(current_code):
            if not _is_ascii_code(current_code):
                result.pop("Code", None)
            elif not _field_value_present(result.get("Spec")):
                result["Spec"] = current_code
                result.pop("Code", None)

    if explicit_name:
        result["Name"] = explicit_name.group(1)
    elif not category_reply:
        current_name = result.get("Name")
        if not _field_value_present(current_name) or _is_ascii_code(current_name):
            chinese_tokens = [
                token for token in _CN_TOKEN_RE.findall(text)
                if not any(word in token for word in _NAME_INTENT_WORDS)
            ]
            if chinese_tokens:
                if _is_ascii_code(current_name) and not _field_value_present(result.get("Spec")):
                    result["Spec"] = current_name
                result["Name"] = chinese_tokens[0]

    if not _field_value_present(result.get("Spec")):
        if explicit_spec:
            result["Spec"] = explicit_spec.group(1)
        else:
            spec_tokens = [
                token for token in _LATIN_TOKEN_RE.findall(text)
                if token.lower() not in _ITEM_STOPWORDS
                and token.lower() != str(result.get("Code", "")).lower()
            ]
            if spec_tokens:
                result["Spec"] = spec_tokens[0]


def _extract_label_named_fields(
    form_key: str, message: str, result: dict[str, Any]
) -> None:
    text = str(message or "")
    form = (load_config().get("forms") or {}).get(form_key) or {}
    for field in form.get("fields") or []:
        key = str(field.get("key") or "")
        label = str(field.get("label") or "")
        # 修改模式下用户常说「备注改为XXX」「规格改为YYY」，
        # 不能只兜底名称类字段，否则新值会被数据库旧值覆盖。
        if not key or len(label) < 2 or field.get("type") != "text":
            continue
        if _field_value_present(result.get(key)):
            continue
        match = re.search(
            re.escape(label)
            + r"\s*(?:改为|改成|变更为|修改为|调整为|设为|更新为|是|为|[:：])\s*([^\s，,。；;「」]+)",
            text,
        )
        if match:
            result[key] = match.group(1).strip()


def _normalize_detail_rows(form: dict[str, Any], result: dict[str, Any]) -> None:
    """把 LLM 返回的明细标签 key 归一成配置 key，并把数字字段转成数值。

    14B 模型偶尔会把 item_fields 的 label 当成 JSON key（如「数量」），
    或把数量写成字符串（如 "50"）；原生表单和后端 API 都无法直接使用。
    """
    for field in form.get("fields") or []:
        if field.get("type") != "detail_list":
            continue
        rows = result.get(field.get("key"))
        if not isinstance(rows, list):
            continue
        item_fields = field.get("item_fields") or []
        by_key = {str(f.get("key") or ""): f for f in item_fields}
        by_label = {str(f.get("label") or ""): f for f in item_fields}
        normalized: list[dict[str, Any]] = []
        for raw in rows:
            if not isinstance(raw, dict):
                continue
            row: dict[str, Any] = {}
            for raw_key, value in raw.items():
                text_key = str(raw_key or "").strip()
                item = by_key.get(text_key) or by_label.get(text_key)
                if not item:
                    continue
                key = str(item.get("key") or "")
                if not key:
                    continue
                if item.get("type") == "number" or key.lower().endswith("qty"):
                    try:
                        number_text = str(value).strip()
                        value = float(number_text) if "." in number_text else int(number_text)
                    except (TypeError, ValueError):
                        pass
                row[key] = value
            if not row:
                continue
            # 单号误抽防护：修改模式下 14B 会把「CK-20261210-0001」这类
            # 业务单号当成明细物料，并把单号中的 20261210 当成数量。
            # 物料编码至少含字母，纯单号样式（字母前缀 + 8 位日期 + 流水）一律丢弃。
            sku_item = next((f for f in item_fields if f.get("lookup") == "sku"), None)
            if sku_item:
                sku_value = str(row.get(str(sku_item.get("key") or ""), "") or "").strip()
                if sku_value and re.match(r"^[A-Za-z]+[-_]?\d{8}[-_]\d+$", sku_value):
                    continue
            normalized.append(row)
        # 即使全部被过滤也要写回空列表，否则旧的伪明细会残留到修改模式里。
        result[field["key"]] = normalized


_LOOKUP_HINTS: dict[str, tuple[str, ...]] = {
    "container": ("容器", "托盘", "箱号"),
    "location": ("库位", "储位", "货位"),
    "sku": ("物料", "料号", "货品", "商品"),
    "warehouse": ("仓库", "库房"),
    "zone": ("库区", "区域"),
    "aisle": ("巷道",),
    "category": ("分类", "类别"),
    "brand": ("品牌",),
    "merchant": ("供应商", "商户", "往来单位"),
    "device": ("设备",),
    "user": ("处理人", "人员", "员工", "质检员", "拣货员"),
}


def _drop_ambiguous_lookup_ids(
    form: dict[str, Any], message: str, result: dict[str, Any]
) -> None:
    """裸编号不能当 lookup：用户没在数字旁点明是哪类对象时清除，防 14B 把“编号879...”误填容器。"""
    text = str(message or "")
    for field in form.get("fields") or []:
        key = str(field.get("key") or "")
        value = result.get(key)
        if field.get("type") != "lookup" or value in (None, ""):
            continue
        value_text = str(value).strip()
        if not re.fullmatch(r"\d{6,}", value_text):
            continue
        hints = _LOOKUP_HINTS.get(str(field.get("lookup") or ""), ())
        pos = text.find(value_text)
        if pos < 0:
            continue
        # 只看紧邻数字前的限定词：「容器编号879...」算，「新增容器装载，编号是879...」不算
        before = text[max(0, pos - 5):pos]
        if not any(hint in before for hint in hints):
            result.pop(key, None)


async def extract_fields(
    form_key: str, message: str, client: Any, mode: str = "create"
) -> dict[str, Any]:
    cfg = load_config()
    form = (cfg.get("forms") or {}).get(form_key)
    if not form:
        return {}
    fields = []
    for field in form.get("fields") or []:
        item = {
            "key": field.get("key"),
            "label": field.get("label"),
            "type": field.get("type"),
            "lookup": field.get("lookup"),
            "options": field.get("options"),
            "prompt": field.get("prompt"),
        }
        if field.get("type") == "detail_list":
            item["item_fields"] = field.get("item_fields") or []
        fields.append(item)


    prompt = EXTRACT_PROMPT.replace("{fields}", json.dumps(fields, ensure_ascii=False)).replace(
        "{message}", message
    )
    try:
        response = await client.chat(
            [{"role": "user", "content": prompt}], options={"temperature": 0}
        )
        text = _normalize(message_content(response))
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
        data = json.loads(text)
        result = data if isinstance(data, dict) else {}
    except Exception as exc:
        _logger.warning("字段抽取失败: %s", exc)
        result = {}


    for field in form.get("fields") or []:
        if field.get("type") != "detail_list":
            continue
        if mode == "update":
            # 修改模式明细以数据库现有值为底；本句没明确给出明细时不要兜底抽取，
            # 否则业务单号会被当成物料、日期会被当成数量。
            if not isinstance(result.get(field.get("key")), list):
                result.pop(field.get("key"), None)
            continue
        rows = result.get(field.get("key"))
        if isinstance(rows, list) and rows:
            continue
        fallback = _extract_detail_rows(field, message)
        if fallback:
            result[field["key"]] = fallback


    _normalize_detail_rows(form, result)
    _extract_warehouse_fields(form, message, result)
    _extract_item_sku_fields(form_key, message, result)
    _extract_label_named_fields(form_key, message, result)
    _drop_ambiguous_lookup_ids(form, message, result)
    return result
