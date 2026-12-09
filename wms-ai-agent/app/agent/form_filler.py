"""对话式表单填充引擎（slot filling）。

职责：
- 识别用户是否想填某张表单（intent）；
- 用 LLM 从当前这句话里抽取字段值（只抽取，不做算术/不编造）；
- 用确定性代码合并已收集字段、算缺失必填项、生成中文追问或预览数据；
- AI 服务只产出"表单草稿 + 预览"，不代理写库；写入由前端用已登录 token 调 WMS API。

配置驱动：config/form_definitions.yaml（唯一真源）。
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from pathlib import Path
from typing import Any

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
    """给前端的表单清单：key + 中文标题 + 问法提示。"""
    cfg = load_config()
    return [
        {"key": key, "title": form.get("title", key), "hints": form.get("intent_hints", [])}
        for key, form in (cfg.get("forms") or {}).items()
    ]


def _normalize(value: Any) -> str:
    return str(value).strip() if value is not None else ""


async def detect_form(question: str, client: Any) -> str | None:
    """判断用户是否想填/改表单，返回 form key；否则 None。用 LLM 分类，受控输出。"""
    cfg = load_config()
    forms = cfg.get("forms") or {}
    if not forms:
        return None
    lines = []
    for key, form in forms.items():
        hints = "、".join(str(h) for h in (form.get("intent_hints") or [])[:6])
        lines.append(f"- {key}（{form.get('title', key)}）：{hints}")
    prompt = (
        "你是意图分类器。判断用户是否想「新建/填写/修改一张业务表单」（如入库单、出库单、移库单、物料档案等）。\n"
        "可选表单：\n" + "\n".join(lines) + "\n"
        "规则：只有用户明确表达要新建/录入/填写/修改某张单据时才归类；单纯查询（查库存、看建议、问预测、问有哪些）一律输出 none。\n"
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
        return answer
    # 兜底：关键词精确匹配
    for key, form in forms.items():
        for hint in form.get("intent_hints") or []:
            if str(hint) in question:
                return key
    return None


# 修改意图：用户明确说要改/编辑某张已存在的记录。
_UPDATE_RE = re.compile(r"(修改|更改|改一下|改下|编辑|更新|调整|变更为|改成|改为)")


def detect_form_mode(question: str) -> str:
    """返回 create 或 update。只识别明确修改动词，避免把"新建"误判为修改。"""
    text = str(question or "")
    if _UPDATE_RE.search(text) and not re.search(r"(新建|新增|填一|我要建|创建)", text):
        return "update"
    return "create"


# 不用 \b：中文也是 \w，"库区A01"里 区/A 之间没有边界，\b 会漏掉。
_CODE_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]*(?:[-_][A-Z0-9]+)+|[A-Za-z]+\d+)(?![A-Za-z0-9])"
)
# 纯字母编码，如 ximenzi /西门子拼音编码；排除字段名等常见词。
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
    """从"修改库区A01，名称改成XX"里抽取用于定位记录的关键词（编码/名称）。

    优先级：显式「编码=xxx」→ 强编码 token → 引号名称 → 纯字母编码 → LLM 兜底。
    """
    text = str(question or "")
    # 1) 用户明说编码/编号时，后面那个 token 就是定位词
    labelled = _LABEL_TOKEN_RE.search(text)
    if labelled:
        return labelled.group(1)
    # 2) 含连字符的大写 token，或 字母+数字 混合 token（A01 / ck1 / AI-AISLE-T）
    token = _CODE_TOKEN_RE.search(text)
    if token:
        return token.group(1)
    # 3) 中文引号内的名称
    quoted = re.search(r"[「『\"']([^」』\"']{2,30})[」』\"']", text)
    if quoted:
        return quoted.group(1)
    # 4) 纯字母编码，如 ximenzi（排除字段名等通用词）
    for candidate in _PLAIN_TOKEN_RE.findall(text):
        if candidate.lower() not in _KEYWORD_STOPWORDS:
            return candidate
    # 5) 兜底：LLM 抽取一个定位词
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
    """确定性合并字段、算缺失、决定是否可预览。不调用 LLM。

    mode=update 时 wms_api 自动切换为对应的 .update 端点（配置缺失则报错提示）。
    """
    cfg = load_config()
    form = (cfg.get("forms") or {}).get(form_key)
    if not form:
        return {"error": f"未知表单：{form_key}"}
    settings = cfg.get("settings") or {}
    max_missing = 3
    try:
        max_missing = max(1, int(settings.get("max_missing_per_turn", 3)))
    except (TypeError, ValueError):
        max_missing = 3

    fields = form.get("fields") or []
    values: dict[str, Any] = {}
    missing: list[dict[str, str]] = []

    # 修改模式：Id 不在表单字段定义里，但 update 接口必须带上，显式透传。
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
        # 只问前 N 个缺失必填项，避免一次问太多
        ask = missing[:max_missing]
        question = "好的，我来帮您" + action + str(form.get("title", form_key)) + "。还差这些信息：\n" + "\n".join(
            f"{i + 1}. {item['prompt']}" for i, item in enumerate(ask)
        )
        if len(missing) > max_missing:
            question += f"\n（还有 {len(missing) - max_missing} 项稍后再问）"

    # 更新模式：把 wms_api 从 .add 切到 .update
    wms_api = form.get("wms_api")
    if mode == "update":
        add_api = str(wms_api or "")
        if add_api.endswith(".add"):
            wms_api = add_api[:-4] + ".update"
        elif add_api.endswith(".generateCodes"):
            # 序列号是系统生成，不支持修改
            return {"error": f"{form.get('title', form_key)}由系统生成，不支持修改。"}

    return {
        "form_key": form_key,
        "title": form.get("title", form_key),
        "mode": mode,
        "wms_api": wms_api,
        "confirm_mode": settings.get("confirm_mode", "preview_only"),
        "fields": fields,          # 前端据此渲染可编辑表单
        "values": values,          # 已收集的值
        "missing": missing,        # 缺失必填项
        "ready": ready,            # 是否可弹预览
        "question": question,
    }


EXTRACT_PROMPT = (
    "你是表单字段抽取器。只从用户这句话里抽取明确给出的字段值，输出 JSON 对象。\n"
    "规则：\n"
    "- 只填用户明确说出的字段，没说的不要编造、不要猜测；\n"
    "- 数字只用阿拉伯数字，不要自己换算单位；\n"
    "- 数量/编码逐字照抄；\n"
    "- 输出格式：{\"字段key\": 值}，没有可抽取字段时输出 {}。\n"
    "字段定义：{fields}\n"
    "用户说：{message}\n"
    "只输出 JSON："
)


# 明细是嵌套结构，14B 在受控 JSON 抽取里经常漏掉；用确定性规则兜底，
# 避免用户说完"物料XXX 100个"后仍被反复追问明细。
_MATERIAL_LABEL_RE = re.compile(
    r"(?:物料|料号|sku|编码)\s*[:：为]?\s*([A-Za-z0-9\u4e00-\u9fa5][A-Za-z0-9\u4e00-\u9fa5\-_]{1,30})",
    re.IGNORECASE,
)
_SKU_TOKEN_RE = re.compile(r"\b([A-Z][A-Z0-9]*(?:[-_][A-Z0-9]+)+)\b")
_QTY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:个|件|箱|托盘|托|pcs|PCS)?")
_WAREHOUSE_NO_RE = re.compile(r"(?:仓库|库位|库区|巷道)\s*\d+")


def _extract_detail_rows(field: dict[str, Any], message: str) -> list[dict[str, Any]]:
    """从"物料AI-BATTERY-01 100个"这类自然语句里确定性抽一行明细。"""
    item_fields = field.get("item_fields") or []
    if not item_fields:
        return []

    # 移库明细只有源/目标库位，没有物料与数量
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

    # 先去掉"仓库1"这类门牌号，避免把 1 当成数量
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
    """仓库编号的确定性兜底：LLM 漏抽时从"入到仓库1"里补齐。"""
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


async def extract_fields(
    form_key: str, message: str, client: Any
) -> dict[str, Any]:
    """用 LLM 从用户消息抽取字段值（只抽取，校验交给确定性代码）。"""
    cfg = load_config()
    form = (cfg.get("forms") or {}).get(form_key)
    if not form:
        return {}
    fields = []
    for field in form.get("fields") or []:
        fields.append({
            "key": field.get("key"),
            "label": field.get("label"),
            "type": field.get("type"),
            "options": field.get("options"),
        })
    # 提示词里含示例 JSON {"字段key": 值}，不能用 str.format（会把示例当占位符），
    # 用显式 replace 替换真实占位符，示例花括号保持原样。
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

    # 嵌套明细兜底：LLM 没抽到时按确定性规则补一行，防止反复追问同一项
    for field in form.get("fields") or []:
        if field.get("type") != "detail_list":
            continue
        rows = result.get(field.get("key"))
        if isinstance(rows, list) and rows:
            continue
        fallback = _extract_detail_rows(field, message)
        if fallback:
            result[field["key"]] = fallback

    # 仓库编号同样兜底：避免用户说了仓库仍被反复追问同一个必填项
    _extract_warehouse_fields(form, message, result)
    return result
