from __future__ import annotations

import json
import logging
import os
import re
import threading
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  
    yaml = None



QUERY_TOOLS = {"query_inventory", "inventory_summary", "stock_movements", "list_records"}
FINAL_RESULT_TOOLS = {
    "wms_recommend_putaway", "wms_recommend_pick",
    "run_simulation", "plan_mapf", "solve_jobasrp",
    "check_blind_input", "check_recheck", "trace_reconcile", "rollback_checklist",
}
DEFAULT_QUERY_LIMIT = 50



_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])-?\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![A-Za-z0-9_])|(?<![A-Za-z0-9_])-?\d+(?:\.\d+)?(?![A-Za-z0-9_])")
_ORDINAL_RE = re.compile(r"(?:第\s*)?\d+\s*(?:步|项|阶段|条|点)(?![A-Za-z0-9_])|方案\s*\d+")


def extract_numbers(text: Any) -> set[str]:
    if text is None:
        return set()
    cleaned = _ORDINAL_RE.sub(" ", str(text))
    return {match.group(0).replace(",", "") for match in _NUMBER_RE.finditer(cleaned)}


def _tool_numbers(executed: list[dict[str, Any]]) -> set[str]:
    return extract_numbers(json.dumps(executed, ensure_ascii=False, default=str))


def _numeric_values(numbers: set[str]) -> set[Decimal]:
    result: set[Decimal] = set()
    for item in numbers:
        try:
            result.add(Decimal(item))
        except (InvalidOperation, ValueError):
            continue
    return result


def has_hallucinated_number(
    answer: str,
    executed: list[dict[str, Any]],
    allowed_text: str = "",
) -> bool:
    """第一层：数字白名单。`allowed_text` 传入用户原始问题，与其余三层同构放行用户自述数字。"""
    answer_numbers = extract_numbers(answer)
    if not answer_numbers:
        return False
    tool_numbers = _tool_numbers(executed) | extract_numbers(allowed_text)

    exact_missing = answer_numbers - tool_numbers
    if not exact_missing:
        return False

    tool_values = _numeric_values(tool_numbers)
    missing_values = _numeric_values(exact_missing) - tool_values
    return bool(missing_values)


# 业务编码 token：含字母与连字符/下划线分隔的编码（SKU-A1 / K01-02-03 / RK-2024-001）。
# 刻意不匹配纯中文状态、PALLET/PICK 这类无分隔符展示值、纯数字（由数字白名单负责），
# 以降低误伤正常中文归纳的风险。
_ENTITY_CODE_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z][A-Za-z0-9_]*(?:[-_][A-Za-z0-9]+)+(?![A-Za-z0-9_])"
)


def has_hallucinated_entity(
    answer: str,
    executed: list[dict[str, Any]],
    allowed_text: str = "",
) -> bool:
    """实体白名单兜底：回答中出现的业务编码必须在工具结果或用户问题里存在。

    只检查带分隔符的编码 token，避免误伤中文状态枚举与展示值。
    `allowed_text` 传入用户原始问题，避免用户自己给出的编码（工具可能查无结果）被误判。
    """
    if not answer:
        return False
    answer_codes = _ENTITY_CODE_RE.findall(str(answer))
    if not answer_codes:
        return False
    corpus = json.dumps(executed, ensure_ascii=False, default=str) + "\n" + str(allowed_text or "")
    allowed = {code.lower() for code in _ENTITY_CODE_RE.findall(corpus)}
    return any(code.lower() not in allowed for code in answer_codes)


# 状态枚举字段与其中文标签词（用于第二层防幻觉：拦截「高风险」被说成「低风险」这类篡改）。
_STATUS_FIELDS: dict[str, tuple[str, ...]] = {
    "risk_level": ("风险", "风险等级"),
    "severity": ("严重度", "严重程度"),
}
_STATUS_VALUES: tuple[str, ...] = ("高", "中", "低", "严重")
# 「低风险」前的动词/程度字（降低风险、较高风险）不是状态判定，排除误伤。
_STATUS_VALUE_PREFIX_BLOCK = "降低增减提升过偏较相降很极"

_STATUS_LABEL_RE = {
    label: re.compile(rf"{label}\s*(?:为|是)?\s*[:：]?\s*([高中低严重]{{1,2}})")
    for labels in _STATUS_FIELDS.values() for label in labels
}


def _collect_status_values(obj: Any, field: str, out: set[str]) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == field and isinstance(value, str) and value.strip():
                out.add(value.strip())
            _collect_status_values(value, field, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_status_values(item, field, out)


def has_contradictory_status(
    answer: str,
    executed: list[dict[str, Any]],
    allowed_text: str = "",
) -> bool:
    """第二层防幻觉：拦截回答里的风险/严重度状态词与工具结果相反（高风险被说成低风险）。

    保守策略：仅当工具结果里 risk_level/severity 有确定取值集合、回答以「风险为低」
    「严重度高」等明确形式写出一个不在工具集合、也不在用户问题里的值时才拦截。
    「降低风险」「较高风险」等动词/程度前缀已排除。中文专名替换（上海仓→北京仓）
    误伤风险过高，不在自动校验范围，作为已知边界在文档披露。
    """
    if not answer:
        return False
    allowed_text = allowed_text or ""
    for field, labels in _STATUS_FIELDS.items():
        tool_values: set[str] = set()
        _collect_status_values(executed, field, tool_values)
        if not tool_values:
            continue
        for label in labels:
            pattern = _STATUS_LABEL_RE.get(label)
            if pattern is None:
                continue
            for match in pattern.finditer(answer):
                value = match.group(1)
                if value not in _STATUS_VALUES:
                    continue
                if value in tool_values or value in allowed_text:
                    continue
                start = match.start(1)
                if start > 0 and answer[start - 1] in _STATUS_VALUE_PREFIX_BLOCK:
                    continue
                return True
    return False


# P1-1 防幻觉扩展：仓库名 / 纯数字 SKU / 状态枚举 / 单位上下文校验。
# 设计原则（避免误伤中文归纳）：
# - 只在「工具结果里出现了确定的候选集合」时才拦截集合外的值；工具结果为空/无该字段则跳过。
# - 回答中出现在用户原始问题里的 token 一律放行（用户自己的输入不是幻觉）。
# - 中文专名替换（上海仓→北京仓）仍不在自动拦截范围（误伤风险过高），仅当工具结果
#   明确给出 warehouse_name 集合且回答写出集合外的「XX仓」时才拦截。
_WAREHOUSE_NAME_RE = re.compile(r"([\u4e00-\u9fff]{2,8}(?:仓|库区|仓库))")
# WMS 订单/任务状态中文词（用于状态枚举白名单校验）
_WMS_STATUS_WORDS = (
    "待收货", "收货中", "待质检", "待上架", "已上架", "已取消", "已作废", "已完成",
    "待拣货", "拣货中", "已拣货", "待打包", "已打包", "待出库", "已出库", "已发运",
    "待处理", "执行中", "已失败", "已回滚", "已挂起",
)
# 计量单位（回答里的「数字+单位」组合需与工具结果一致）
_UNIT_TOKENS = ("件", "箱", "托", "托盘", "料箱", "个", "千克", "公斤", "克", "米", "立方厘米", "小时", "分钟", "天")


def _collect_string_values(obj: Any, keys: set[str], out: set[str]) -> None:
    """递归收集工具结果里指定字段的字符串值。"""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in keys and isinstance(value, (str, int)) and str(value).strip():
                out.add(str(value).strip())
            _collect_string_values(value, keys, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_string_values(item, keys, out)


def _collect_numeric_sku_codes(executed: list[dict[str, Any]]) -> set[str]:
    """收集工具结果里纯数字形态的 sku_code（如 12345）。"""
    out: set[str] = set()

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key in {"sku_code", "skuCode", "material_code"} and isinstance(value, (str, int)):
                    text = str(value).strip()
                    if text.isdigit():
                        out.add(text)
                walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(executed)
    return out


def has_hallucinated_context(
    answer: str,
    executed: list[dict[str, Any]],
    allowed_text: str = "",
    warehouse_label_map: dict[str, str] | None = None,
) -> bool:
    """第三层防幻觉：仓库名 / 纯数字 SKU / 状态枚举 / 单位上下文校验。

    保守策略：
    - 用户问题里出现的 token 一律放行；
    - 仅当工具结果给出确定候选集合时，才拦截回答里集合外的值；
    - 不做中文专名的语义推断（如「上海仓→北京仓」语义替换），只做白名单命中判定。
    """
    if not answer:
        return False
    allowed = allowed_text or ""

    # 1) 仓库名：工具结果给了 warehouse_name / warehouse_code 集合时，回答里的「XX仓」须命中。
    tool_warehouses: set[str] = set()
    _collect_string_values(executed, {"warehouse_name", "warehouse_code"}, tool_warehouses)
    if warehouse_label_map:
        tool_warehouses.update(str(value) for value in warehouse_label_map.values())
    if tool_warehouses:
        for match in _WAREHOUSE_NAME_RE.finditer(answer):
            token = match.group(1)
            # 中文前缀贪婪会把「库存在上海仓」整体捕获；从尾部滑窗截取 2-4 字+后缀
            # 作为可能的仓库名，任一命中白名单/用户问题即放行，避免误伤正常句子。
            candidates = {token}
            for size in (2, 3, 4):
                if len(token) > size:
                    tail = token[-size - 1:]
                    candidates.add(tail)
            if any(
                cand in allowed or any(cand in known or known in cand for known in tool_warehouses)
                for cand in candidates
            ):
                continue
            return True

    # 2) 纯数字 SKU：仅检查「SKU/物料/料号:数字」上下文里的数字，避免把数量/日期误判。
    numeric_skus = _collect_numeric_sku_codes(executed)
    if numeric_skus:
        for match in re.finditer(r"(?:SKU|物料|料号)\s*[:：]?\s*(\d{4,})", answer, re.I):
            if match.group(1) not in numeric_skus and match.group(1) not in allowed:
                return True

    # 3) 状态枚举：工具结果给出明确状态词时，回答里的 WMS 状态词须命中集合。
    tool_status_words: set[str] = set()
    _collect_string_values(executed, {"status_display", "status_label", "status_text"}, tool_status_words)
    for field in ("status", "task_status", "order_status"):
        _collect_string_values(executed, {field}, tool_status_words)
    if tool_status_words:
        for word in _WMS_STATUS_WORDS:
            if word in answer and word not in tool_status_words and word not in allowed:
                # 仅当工具结果状态词里存在「同族」词时拦截（避免无关回答误伤）
                if any(shard in known for known in tool_status_words for shard in (word[:2], word[-2:])):
                    return True

    # 4) 单位：工具结果给出单位字段时，回答里的「数字+单位」单位须命中集合。
    tool_units: set[str] = set()
    _collect_string_values(executed, {"unit", "unit_name", "uom"}, tool_units)
    if tool_units:
        for unit in _UNIT_TOKENS:
            if re.search(rf"\d\s*{unit}", answer) and unit not in tool_units and unit not in allowed:
                # 时间单位（天/小时/分钟）常由算法推导，不作为强拦截，避免误伤
                if unit not in {"天", "小时", "分钟"}:
                    return True
    return False


# 第 36 轮：数值-实体绑定校验（防 label swap：把 A 物料的数量说成 B 物料的数量）。
# has_hallucinated_number 只校验数字是否出现在工具结果全局，无法发现归属错配。
# 本校验仅在高置信条件下拦截：同一句内唯一 SKU 的数量既不是该 SKU 的真实数量、
# 又恰好是另一个 SKU 的真实数量，且不是用户自己给出的数字。
_BINDING_QTY_FIELDS = {
    "available_qty", "on_hand_qty", "frozen_qty", "locked_qty",
    "forecast_qty", "suggested_qty", "in_transit_qty", "qty", "quantity",
    "effective_available_qty", "total_quantity", "total_items",
}
_NUMERIC_SKU_RE = re.compile(r"(?:SKU|物料|料号)\s*[:：]?\s*(\d{4,})", re.I)


def _binding_map(executed: list[dict[str, Any]], entity_field: str = "sku_code") -> dict[str, set[str]]:
    """从工具结果抽取 {实体编码: 数量字符串集合}，仅作保守绑定白名单。"""
    bindings: dict[str, set[str]] = {}

    def walk(obj: Any) -> None:
        if isinstance(obj, dict):
            entity = obj.get(entity_field)
            if isinstance(entity, (str, int)) and str(entity).strip():
                key = str(entity).strip()
                vals: set[str] = set()
                for field in _BINDING_QTY_FIELDS:
                    value = obj.get(field)
                    if isinstance(value, (str, int, float, Decimal)):
                        try:
                            Decimal(str(value))
                            vals.add(str(value).strip())
                        except (InvalidOperation, ValueError):
                            continue
                if vals:
                    bindings.setdefault(key, set()).update(vals)
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(executed)
    return bindings


def has_hallucinated_binding(
    answer: str,
    executed: list[dict[str, Any]],
    allowed_text: str = "",
) -> bool:
    """高置信数值-实体归属错配检测；条件不满足一律放行，宁可漏报不误伤。"""
    if not answer:
        return False
    bindings = _binding_map(executed)
    if len(bindings) < 2:
        return False
    allowed_values = _numeric_values(extract_numbers(allowed_text or ""))
    for segment in re.split(r"[。；;\n]", str(answer)):
        codes = set(_ENTITY_CODE_RE.findall(segment))
        codes.update(match.group(1) for match in _NUMERIC_SKU_RE.finditer(segment))
        if len(codes) != 1:
            continue
        entity = next(iter(codes))
        if entity not in bindings:
            continue
        own = _numeric_values(bindings[entity])
        others: set[Decimal] = set()
        for other_entity, vals in bindings.items():
            if other_entity != entity:
                others |= _numeric_values(vals)
        stripped = _ENTITY_CODE_RE.sub(" ", segment)
        stripped = _NUMERIC_SKU_RE.sub(" ", stripped)
        seg_values = _numeric_values(extract_numbers(stripped)) - allowed_values
        if seg_values and (seg_values & others) and not (seg_values & own):
            return True
    return False


# P1-4：订单/任务状态枚举（Admin.NET 口径）纳入第三层校验。
# 仅对高置信互斥终态做显式冲突拦截，避免不同单据类型状态编号混用造成误伤。
_ORDER_STATUS_ENUM: dict[str, dict[int, str]] = {
    "order_status": {0: "已作废", 9: "已出库"},
    "task_status": {3: "已完成"},
}
_ORDER_STATUS_MUTUALLY_EXCLUSIVE: dict[str, tuple[str, ...]] = {
    "order_status": ("已出库", "待出库", "已作废"),
    "task_status": ("已完成", "待拣货", "拣货中"),
}


def has_contradictory_order_status(
    answer: str,
    executed: list[dict[str, Any]],
    allowed_text: str = "",
) -> bool:
    """P1-4：订单/任务状态枚举冲突拦截（如 9=已出库 被说成「待出库」）。"""
    if not answer:
        return False
    allowed = allowed_text or ""
    for field, enum_map in _ORDER_STATUS_ENUM.items():
        values: set[int] = set()
        _collect_string_values(executed, {field}, values)
        numeric = set()
        for value in values:
            try:
                numeric.add(int(str(value)))
            except (TypeError, ValueError):
                continue
        if not numeric or not all(code in enum_map for code in numeric):
            continue
        actual_words = {enum_map[code] for code in numeric}
        for word in _ORDER_STATUS_MUTUALLY_EXCLUSIVE[field]:
            if word in actual_words or word in allowed:
                continue
            if word in answer:
                return True
    return False


def has_hallucinated_warehouse_binding(
    answer: str,
    executed: list[dict[str, Any]],
    allowed_text: str = "",
) -> bool:
    """P1-4：仓名-数值归属错配（「A 仓 100 件」被说成「B 仓 100 件」）。

    仅在高置信条件下拦截：同一句唯一仓名在工具结果有确定绑定，且句中数量
    属于其他仓、不属于本仓、也不是用户自述数字。
    """
    if not answer:
        return False
    bindings = _binding_map(executed, entity_field="warehouse_name")
    if len(bindings) < 2:
        return False
    allowed_values = _numeric_values(extract_numbers(allowed_text or ""))
    for segment in re.split(r"[。；;\n]", str(answer)):
        matches = list(_WAREHOUSE_NAME_RE.finditer(segment))
        warehouses: set[str] = set()
        for match in matches:
            token = match.group(1)
            for size in (2, 3, 4):
                if len(token) > size:
                    warehouses.add(token[-size - 1:])
                warehouses.add(token)
        warehouses = {name for name in warehouses if name in bindings}
        if len(warehouses) != 1:
            continue
        warehouse = next(iter(warehouses))
        own = _numeric_values(bindings[warehouse])
        others: set[Decimal] = set()
        for other_name, vals in bindings.items():
            if other_name != warehouse:
                others |= _numeric_values(vals)
        numbers = _numeric_values(extract_numbers(segment)) - allowed_values
        if numbers and (numbers & others) and not (numbers & own):
            return True
    return False


_FIELD_LABELS = {
    "ok": "执行结果",
    "error": "错误信息",
    "count": "条数",
    "meta": "附加信息",
    "tool": "工具",
    "type": "类型",
    "doc_no": "单号",
    "sku_code": "物料编码",
    "sku_name": "物料名称",
    "delta_qty": "差异量",
    "severity": "严重度",
    "clue": "线索",
    "name": "名称",
    "code": "编码",
    "qty": "数量",
    "quantity": "数量",
    "warehouse_name": "仓库名称",
    "warehouse_code": "仓库编码",
    "warehouse_id": "仓库ID",
    "movement_type": "流水类型",
    "direction": "方向",
    "biz_no": "业务单号",
    "occurred_at": "发生时间",
    "location_code": "库位编码",
    "status": "状态",
    "message": "说明",
    "result": "结果",
    "suggestions": "建议",
    "data_quality": "数据质量",
    "anchor_assumption": "锚点假设",
    "warnings": "警告",
    "confidence": "可信度",
    "sample_days": "样本天数",
    "movement_count": "流水数",
    "requires_confirmation": "需人工确认",
    "note": "备注",
    "current_location": "当前库位",
    "suggested_location": "建议库位",
    "reason": "原因",
    "expected_gain": "预期收益",
    "score": "评分",
    "order_numbers": "订单编号",
    "sku_count": "物料数",
    "total_quantity": "总数量",
    "clustering_basis": "分组依据",
    "priority_distribution": "优先级分布",
    "location_status": "库位状态",
    "forecast_qty": "预测数量",
    "method": "方法",
    "risk_level": "风险等级",
    "days_to_stockout": "预计缺货天数",
    "suggested_qty": "建议数量",
    "source_warehouse": "来源仓库",
    "target_warehouse": "目标仓库",
    "estimated_distance": "预估距离",
    "estimated_minutes": "预估耗时",
    "stop_count": "停靠点数",
    "ordered_locations": "库位顺序",
    "avg_orders_per_day": "日均订单数",
    "suggested_headcount": "日均人力当量FTE（非排班人数）",
    "delay_hours": "延迟小时数",
    "next_maintenance_window": "下次维护窗口",
    "avg_interval_days": "平均间隔天数",
    "on_hand_qty": "账面量",
    "frozen_qty": "冻结量",
    "locked_qty": "锁定量",
    "available_qty": "可用量",
    "total_items": "库存记录数",
    "total_skus": "物料种类数",
    "total_warehouses": "仓库数",
    "unit": "单位",
}


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_LABELS_PATH = _PROJECT_ROOT / "config" / "field_labels.yaml"
_LABELS_CONFIG_ENVS = ("FIELD_LABELS_CONFIG", "WMS_FIELD_LABELS_CONFIG")
_ADAPTER_ENVS = ("WMS_ADAPTER", "ACTIVE_ADAPTER")
_ADAPTER_KEYS = (
    "adapter",
    "adapter_name",
    "active_adapter",
    "wms_adapter",
    "source_adapter",
    "wms",
)
_logger = logging.getLogger(__name__)
# key -> ((mtime_ns, size), sections, source_path)
_LABELS_CACHE: dict[str, tuple[tuple[int, int], dict[str, dict[str, str]], str]] = {}
_LABELS_LOCK = threading.Lock()


def _labels_path() -> Path:
    for env_name in _LABELS_CONFIG_ENVS:
        raw = os.environ.get(env_name)
        if raw and raw.strip():
            path = Path(raw.strip()).expanduser()
            return path if path.is_absolute() else _PROJECT_ROOT / path
    return _DEFAULT_LABELS_PATH


def _load_label_sections(path: Path | None = None) -> dict[str, dict[str, str]] | None:
    target = path or _labels_path()
    cache_key = str(target)
    try:
        stat = target.stat()
    except OSError:
        with _LABELS_LOCK:
            _LABELS_CACHE.pop(cache_key, None)
        return None
    stamp = (stat.st_mtime_ns, stat.st_size)
    with _LABELS_LOCK:
        cached = _LABELS_CACHE.get(cache_key)
        if cached is not None and cached[0] == stamp:
            return cached[1]

    try:
        raw = target.read_text(encoding="utf-8")
        data = yaml.safe_load(raw) if yaml is not None else None
    except Exception as exc:
        _logger.warning("字段标签配置加载失败，使用 deprecated fallback: %s (%s)", target, exc)
        with _LABELS_LOCK:
            _LABELS_CACHE.pop(cache_key, None)
        return None
    if not isinstance(data, dict) or not isinstance(data.get("default"), dict):
        _logger.warning("字段标签配置缺少 default 段，使用 deprecated fallback: %s", target)
        with _LABELS_LOCK:
            _LABELS_CACHE.pop(cache_key, None)
        return None

    sections: dict[str, dict[str, str]] = {}
    for name, values in data.items():
        if isinstance(values, dict):
            sections[str(name)] = {
                str(key): str(value) for key, value in values.items() if value is not None
            }
    with _LABELS_LOCK:
        _LABELS_CACHE[cache_key] = (stamp, sections, str(target))
    _logger.debug("字段标签配置已加载: %s (sections=%s)", target, sorted(sections))
    return sections


def _adapter_from_mapping(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    for key in _ADAPTER_KEYS:
        candidate = value.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return None


def _resolve_adapter(adapter: Any = None, source: Any = None) -> str | None:
    if isinstance(adapter, str) and adapter.strip():
        return adapter.strip()
    candidate = _adapter_from_mapping(source)
    if candidate:
        return candidate
    if isinstance(source, dict):
        for nested in ("result", "meta"):
            candidate = _adapter_from_mapping(source.get(nested))
            if candidate:
                return candidate
    elif isinstance(source, (list, tuple)):
        for item in source:
            candidate = _resolve_adapter(None, item)
            if candidate:
                return candidate
    for env_name in _ADAPTER_ENVS:
        raw = os.environ.get(env_name)
        if raw and raw.strip():
            return raw.strip()
    return None


def _label(key: Any, adapter: str | None = None) -> str:
    text = str(key)
    sections = _load_label_sections()
    if sections is None:
        return _FIELD_LABELS.get(text, text)
    current = _resolve_adapter(adapter)
    if current and current in sections and text in sections[current]:
        return sections[current][text]
    default = sections.get("default", {})
    return default.get(text, text)


def _format_value(value: Any, adapter: str | None = None) -> str:
    if isinstance(value, Decimal) and value == 0:
        return "0"
    if isinstance(value, (Decimal, float)):
        text = str(value)
        if "e" in text.lower():
            try:
                return format(Decimal(text), "f")
            except InvalidOperation:
                return text
    if isinstance(value, dict):
        return "，".join(
            f"{_label(key, adapter)}：{_format_value(item, adapter)}"
            for key, item in value.items()
            if item is not None
        )
    if isinstance(value, list):
        return "、".join(
            _format_value(item, adapter) for item in value if item is not None
        )
    return str(value)


def render_tool_readable(call: Any, adapter: str | None = None) -> str:
    if not isinstance(call, dict):
        return json.dumps(call, ensure_ascii=False, default=str)
    adapter = _resolve_adapter(adapter, call)
    name = str(call.get("name") or "未命名工具")
    result = call.get("result")
    lines = [f"工具：{name}"]
    if not isinstance(result, dict):
        lines.append(f"结果：{_format_value(result, adapter)}")
        return "\n".join(lines)

    # P0-A：fail_closed 空结果必须显式声明「不是 0 个候选」，禁止渲染成「无可用库位」。
    result_meta = result.get("meta") if isinstance(result.get("meta"), dict) else {}
    if result_meta.get("fail_closed") is True:
        lines.append(
            "说明：未标定前置参数，已拒绝输出建议（不是 0 个候选）；"
            "请先完成现场标定后重新提问"
        )

    for key in ("ok", "error", "count", "meta"):
        if key in result and result[key] is not None:
            lines.append(f"{_label(key, adapter)}：{_format_value(result[key], adapter)}")

    data = result.get("data")
    if isinstance(data, list) and all(isinstance(item, dict) for item in data):
        lines.append("明细：")
        if not data:
            lines.append(
                "明细：未输出（未标定前置参数，拒绝生成；非 0 个候选）"
                if result_meta.get("fail_closed") is True else "无明细条目"
            )
        for item in data:
            segments = [
                f"{_label(key, adapter)}：{_format_value(value, adapter)}"
                for key, value in item.items()
                if value is not None
            ]
            lines.append("• " + ("；".join(segments) if segments else "工具未提供字段"))
    elif isinstance(data, dict):
        lines.append("内容：")
        for key, value in data.items():
            if value is not None:
                lines.append(f"{_label(key, adapter)}：{_format_value(value, adapter)}")
    elif data is not None:
        lines.append(f"内容：{json.dumps(data, ensure_ascii=False, default=str)}")
    return "\n".join(lines)


def render_executed_fallback(
    executed: list[dict[str, Any]], adapter: str | None = None
) -> str:
    adapter = _resolve_adapter(adapter, executed)
    lines = ["工具返回结果（数字逐字照抄，未经模型改写）："]
    for call in executed:
        lines.append(render_tool_readable(call, adapter))
    return "\n".join(lines)


def render_customer_fallback(
    executed: list[dict[str, Any]], adapter: str | None = None
) -> str:
    """Customer-facing deterministic answer: Chinese labels, verbatim numbers, no tool names."""
    adapter = _resolve_adapter(adapter, executed)
    lines: list[str] = ["以下为查询结果（数字与系统记录一致）："]
    for call in executed:
        if not isinstance(call, dict):
            continue
        result = call.get("result")
        if not isinstance(result, dict):
            continue
        if result.get("error"):
            lines.append(f"说明：{result['error']}")
            continue
        result_meta = result.get("meta") if isinstance(result.get("meta"), dict) else {}
        if result_meta.get("fail_closed") is True:
            lines.append(
                "说明：未标定前置参数，已拒绝输出建议（不是 0 个候选）；"
                "请先完成现场标定后重新提问"
            )
            continue
        data = result.get("data")
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    segments = [
                        f"{_label(key, adapter)}：{_format_value(value, adapter)}"
                        for key, value in item.items()
                        if value is not None and key not in _CUSTOMER_HIDDEN_KEYS
                    ]
                    lines.append("• " + ("；".join(segments) if segments else "无明细"))
                elif item is not None:
                    lines.append(f"• {_format_value(item, adapter)}")
        elif isinstance(data, dict):
            for key, value in data.items():
                if value is not None and key not in _CUSTOMER_HIDDEN_KEYS:
                    lines.append(f"{_label(key, adapter)}：{_format_value(value, adapter)}")
        elif data is not None:
            lines.append(f"结果：{_format_value(data, adapter)}")
        count = result.get("count")
        if isinstance(count, int):
            lines.append(f"共 {count} 条")
    return "\n".join(lines)


def _first_present(item: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = item.get(key)
        if value is not None and str(value) != "":
            return str(value)
    return None


def _sku_label(item: dict[str, Any]) -> str | None:
    code = _first_present(item, ("sku_code", "code"))
    name = _first_present(item, ("sku_name", "name"))
    if code and name and code != name:
        return f"{code}（{name}）"
    return code or name


def _count(result: dict[str, Any], fallback: int) -> str:
    value = result.get("count")
    return str(value) if value is not None else str(fallback)


def _maybe_truncated(result: dict[str, Any], arguments: Any) -> bool:
    meta = result.get("meta")
    if isinstance(meta, dict) and meta.get("truncated") is True:
        return True
    limit = arguments.get("limit") if isinstance(arguments, dict) else None
    if limit is None:
        limit = DEFAULT_QUERY_LIMIT
    try:
        count = result.get("count")
        return count is not None and int(count) >= int(limit)
    except (TypeError, ValueError):
        return False


def _render_query_inventory(
    result: dict[str, Any], arguments: Any, adapter: str | None = None
) -> list[str]:
    data = result.get("data")
    rows = data if isinstance(data, list) else []
    lines = ["查询到的库存明细如下："]
    for item in rows:
        if not isinstance(item, dict):
            continue
        label_parts: list[str] = []
        warehouse = _first_present(item, ("warehouse_name", "warehouse_code"))
        sku = _sku_label(item)
        if warehouse:
            label_parts.append(warehouse)
        if sku:
            label_parts.append(sku)
        label = " / ".join(label_parts) if label_parts else "仓库与物料信息未提供"

        segments: list[str] = []
        for key in ("on_hand_qty", "available_qty"):
            if key in item and item[key] is not None:
                segments.append(f"{_label(key, adapter)} {item[key]}")
        unit = item.get("unit")
        if unit is not None and str(unit) != "":
            segments.append(f"{_label('unit', adapter)} {unit}")
        lines.append(
            f"{label}：{'，'.join(segments)}"
            if segments
            else f"{label}：工具未提供数量字段"
        )
    lines.append(f"共 {_count(result, len(rows))} 条")
    if _maybe_truncated(result, arguments):
        lines.append("可能仅显示部分数据（已达到查询返回上限）。")
    return lines


def _render_inventory_summary(
    result: dict[str, Any], adapter: str | None = None
) -> list[str]:
    data = result.get("data")
    summary = data if isinstance(data, dict) else {}
    lines = ["查询到的库存汇总如下："]
    fields = (
        "total_items",
        "total_skus",
        "total_warehouses",
        "on_hand_qty",
        "frozen_qty",
        "locked_qty",
        "available_qty",
    )
    for key in fields:
        if key in summary and summary[key] is not None:
            lines.append(f"{_label(key, adapter)}：{summary[key]}")
    return lines


def _render_stock_movements(
    result: dict[str, Any], arguments: Any, adapter: str | None = None
) -> list[str]:
    data = result.get("data")
    rows = data if isinstance(data, list) else []
    lines = ["查询到的库存流水如下："]
    fields = (
        "warehouse_id",
        "location_code",
        "movement_type",
        "direction",
        "quantity",
        "occurred_at",
    )
    for item in rows:
        if not isinstance(item, dict):
            continue
        label_parts: list[str] = []
        sku = _sku_label(item)
        biz_no = _first_present(item, ("biz_no",))
        if sku:
            label_parts.append(f"物料 {sku}")
        if biz_no:
            label_parts.append(f"单号 {biz_no}")
        label = " / ".join(label_parts) if label_parts else "流水标识未提供"
        field_values = _load_display_values().get("field_value_maps") or {}
        segments = []
        for key in fields:
            if key not in item or item[key] is None:
                continue
            raw_value = item[key]

            mapped = (field_values.get(key) or {}).get(str(raw_value))
            display = str(mapped) if mapped else str(raw_value)
            field_label = "流水类型" if (key == "direction" and mapped) else _label(key, adapter)
            sep = "：" if (key == "direction" and mapped) else " "
            segments.append(f"{field_label}{sep}{display}")
        lines.append(
            f"{label}：{'，'.join(segments)}"
            if segments
            else f"{label}：工具未提供流水字段"
        )
    lines.append(f"共 {_count(result, len(rows))} 条")
    if _maybe_truncated(result, arguments):
        lines.append("可能仅显示部分数据（已达到查询返回上限）。")
    return lines



_DISPLAY_VALUES_PATH = _PROJECT_ROOT / "config" / "display_values.yaml"
_DISPLAY_VALUES_CACHE: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
_LAST_GOOD_DISPLAY_VALUES: dict[str, Any] | None = None


_FALLBACK_DISPLAY_VALUES: dict[str, Any] = {
    "value_labels": {
        "location_unavailable": "库位坐标不可用", "location_available": "库位坐标可用",
        "no_location": "无可用库位", "partial_data": "数据不完整", "no_data": "无数据",
        "available": "可用", "unavailable": "不可用",
    },
    "strip_warning_prefix": ["location_unavailable", "location_available", "no_location"],
    "warehouse_codes": {"ck1": "仓库1", "ck2": "仓库2"},
}


def _load_display_values() -> dict[str, Any]:
    global _LAST_GOOD_DISPLAY_VALUES
    key = str(_DISPLAY_VALUES_PATH)
    try:
        stat = _DISPLAY_VALUES_PATH.stat()
    except OSError:
        with _LABELS_LOCK:
            _DISPLAY_VALUES_CACHE.pop(key, None)
        return _FALLBACK_DISPLAY_VALUES
    stamp = (stat.st_mtime_ns, stat.st_size)
    with _LABELS_LOCK:
        cached = _DISPLAY_VALUES_CACHE.get(key)
        if cached is not None and cached[0] == stamp:
            _LAST_GOOD_DISPLAY_VALUES = cached[1]
            return cached[1]
    def _last_good() -> dict[str, Any]:
        global _LAST_GOOD_DISPLAY_VALUES
        cached = _DISPLAY_VALUES_CACHE.get(key)
        if cached:
            return cached[1]
        return _LAST_GOOD_DISPLAY_VALUES or _FALLBACK_DISPLAY_VALUES

    try:
        raw = _DISPLAY_VALUES_PATH.read_text(encoding="utf-8")
        data = yaml.safe_load(raw) if yaml is not None else None
    except Exception as exc:
        _logger.warning("展示值配置读取失败，沿用上一次成功的缓存: %s (%s)", _DISPLAY_VALUES_PATH, exc)
        return _last_good()
    if not isinstance(data, dict):
        _logger.warning("展示值配置内容为空或格式错误，沿用上一次成功的缓存: %s", _DISPLAY_VALUES_PATH)
        return _last_good()
    with _LABELS_LOCK:
        _DISPLAY_VALUES_CACHE[key] = (stamp, data)
        _LAST_GOOD_DISPLAY_VALUES = data
    return data


def _warehouse_names_from_executed(executed: list[dict[str, Any]]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for call in executed:
        result = call.get("result") if isinstance(call, dict) else None
        data = result.get("data") if isinstance(result, dict) else None
        rows = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
        for row in rows:
            if not isinstance(row, dict):
                continue
            code = row.get("warehouse_code")
            name = row.get("warehouse_name")
            if code and name and str(code) != str(name):
                mapping[str(code).strip()] = str(name).strip()
    return mapping





_DATETIME_RE = re.compile(
    r"(?<!\d)"
    r"(?P<year>\d{4})[-/](?P<month>\d{1,2})[-/](?P<day>\d{1,2})"
    r"(?:[T ](?P<hour>\d{1,2}):(?P<minute>\d{1,2})"
    r"(?::(?P<second>\d{1,2}))?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?"
    r"(?!\d)"
)


def humanize_datetime(text: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        year = match.group("year")
        month = int(match.group("month"))
        day = int(match.group("day"))
        date_part = f"{year}年{month:02d}月{day:02d}日"
        hour = match.group("hour")
        if hour is None:
            return date_part
        minute = int(match.group("minute"))
        second = int(match.group("second") or 0)
        return f"{date_part} {int(hour):02d}时{minute:02d}分{second:02d}秒"

    return _DATETIME_RE.sub(_replace, str(text or ""))


def humanize_technical_values(
    text: str, executed: list[dict[str, Any]] | None = None
) -> str:
    cfg = _load_display_values()
    value_labels = dict(cfg.get("value_labels") or {})
    strip_prefixes = list(cfg.get("strip_warning_prefix") or [])
    wh_map = dict(cfg.get("warehouse_codes") or {})
    if executed:
        wh_map = {**wh_map, **_warehouse_names_from_executed(executed)}

    out = str(text or "")


    for code, name in wh_map.items():
        if not code or not name:
            continue
        out = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(code)}(?![A-Za-z0-9_])", str(name), out)


    for prefix in strip_prefixes:
        out = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(prefix)}\s*[:：]\s*", "", out)



    for en in sorted(value_labels, key=len, reverse=True):
        zh = value_labels[en]
        if not en:
            continue
        out = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(en)}(?![A-Za-z0-9_])", str(zh), out, flags=re.IGNORECASE)

    # Customer-facing text must not contain Markdown markers.
    out = out.replace("`", "")
    out = re.sub(r"\*\*(.+?)\*\*", r"\1", out)
    out = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"\1", out)

    # Map business codes that appear next to their Chinese field label.
    field_values = cfg.get("field_value_maps") or {}
    for field, mapping in field_values.items():
        if not isinstance(mapping, dict):
            continue
        label = _label(field) or str(field)
        for code, mapped_text in mapping.items():
            code_text = str(code)
            if not code_text:
                continue
            pattern = rf"({re.escape(label)}\s*[:：]?\s*)({re.escape(code_text)})(?![0-9])"
            out = re.sub(pattern, rf"\g<1>{mapped_text}", out)

    # LLM occasionally narrates tool identity; keep the wording customer-facing.
    out = re.sub(r"工具\s*的\s*(?:查询)?结果", "结果", out)
    out = re.sub(r"工具\s*的建议", "结果", out)
    out = re.sub(r"工具\s*返回(?:的结果)?", "系统查询结果", out)

    # Expand scientific notation to plain decimals, including tiny non-zero values.
    def _expand_sci(match: re.Match[str]) -> str:
        token = match.group(0)
        try:
            number = Decimal(token)
        except InvalidOperation:
            return token
        if number == 0:
            return "0"
        return format(number, "f")

    out = re.sub(
        r"(?<![A-Za-z0-9])-?\d+(?:\.\d+)?[Ee][+-]?\d+(?![A-Za-z0-9])",
        _expand_sci,
        out,
    )

    # English standalone keys still unmapped fall back to the field-label table.
    sections = _load_label_sections() or {}
    label_map: dict[str, str] = dict(_FIELD_LABELS)
    default_section = sections.get("default")
    if isinstance(default_section, dict):
        label_map.update(default_section)
    for en in sorted(label_map, key=len, reverse=True):
        if not en or en in value_labels:
            continue
        zh = label_map[en]
        out = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(en)}\s*[:：]", f"{zh}：", out)

    return out


def _render_list_records(result: dict[str, Any]) -> list[str]:
    meta = result.get("meta") or {}
    title = str(meta.get("title") or "记录")
    rows = result.get("data")
    if not isinstance(rows, list):
        rows = []
    labels: dict[str, str] = {}
    raw_labels = meta.get("labels") or {}
    if isinstance(raw_labels, dict):
        labels = {str(k): str(v) for k, v in raw_labels.items()}
    columns = [str(c) for c in (meta.get("columns") or labels.keys())]

    lines = [f"查询到的{title}如下："]
    for item in rows:
        if not isinstance(item, dict):
            continue
        parts = []
        for col in columns:
            value = item.get(col)
            if value is None or str(value).strip() == "":
                continue
            parts.append(f"{labels.get(col, col)} {value}")
        lines.append("；".join(parts) if parts else "（该条无可展示字段）")
    count = result.get("count")
    total = count if isinstance(count, int) else len(rows)
    lines.append(f"共 {total} 条")
    if total >= int((meta.get("limit") or 200)):
        lines.append("可能仅显示部分数据（已达到查询返回上限）。")
    return lines


# P3-1：声明式渲染注册表（新增查询工具只需注册渲染器，无需改 if-elif 分支）。
QUERY_RENDERERS: dict[str, Any] = {
    "query_inventory": lambda result, arguments, adapter: _render_query_inventory(result, arguments, adapter),
    "inventory_summary": lambda result, arguments, adapter: _render_inventory_summary(result, adapter),
    "stock_movements": lambda result, arguments, adapter: _render_stock_movements(result, arguments, adapter),
    "list_records": lambda result, arguments, adapter: _render_list_records(result),
}


def register_query_renderer(name: str, renderer: Any) -> None:
    """工具定义声明 render_hint/render_template 后，通过本入口注入渲染器。"""
    QUERY_RENDERERS[name] = renderer


def render_query_answer(
    executed: list[dict[str, Any]],
    adapter: str | None = None,
    renderers: dict[str, Any] | None = None,
) -> str | None:
    table = {**QUERY_RENDERERS, **(renderers or {})}
    allowed = set(QUERY_TOOLS) | set(FINAL_RESULT_TOOLS) | set(table)
    if not executed or not all(isinstance(call, dict) for call in executed):
        return None
    adapter = _resolve_adapter(adapter, executed)
    for call in executed:
        if call.get("name") not in allowed:
            return None
        result = call.get("result")
        if not isinstance(result, dict) or result.get("ok") is not True:
            return None

    lines: list[str] = []
    for call in executed:
        name = call["name"]
        result = call["result"]
        arguments = call.get("arguments")
        renderer = table.get(name)
        if renderer is not None:
            lines.extend(renderer(result, arguments, adapter))
        elif name in FINAL_RESULT_TOOLS:
            meta = result.get("meta") or {}
            final_answer = meta.get("final_answer")
            lines.append(str(final_answer) if final_answer else render_tool_readable(call, adapter))
    return "\n".join(lines)


# Internal algorithm explanation fields are hidden from the LLM customer view.
# They exist for algorithm review and audit only (parameters, thresholds, Greek letters).
# This affects the LLM view only; the audit trail keeps the original executed payload.
_CUSTOMER_HIDDEN_KEYS = {
    "method", "method_note", "basis", "clustering_basis", "anchor_assumption",
    "assumption", "model_note", "algorithm_note", "computation", "formula",
    "confidence_low_pct", "confidence_high_pct", "trend_smoothing",
    "trend_min", "trend_max", "density_basis", "distance_basis",
}


def customer_view_value(value: Any) -> Any:
    """Recursively clean tool results: hide technical fields, keep all business numbers and codes."""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            if key in _CUSTOMER_HIDDEN_KEYS:
                display_key = f"{key}_display"
                if display_key in value:
                    cleaned[key] = value[display_key]
                continue
            if key.endswith("_display"):
                continue
            cleaned[key] = customer_view_value(item)
        return cleaned
    if isinstance(value, list):
        return [customer_view_value(item) for item in value]
    return value


def collect_warnings(executed: list[dict[str, Any]], max_depth: int = 10) -> list[str]:
    """跨工具统一收集告警，供 UI 集中展示。

    各算法散布在 warnings / data_warning / issues 等字段中，字段形状不一
    （字符串、字符串数组、OCR issues 字典数组）。这里做递归扫描 + 去重 +
    保持出现顺序，不修改任何工具原始返回；无告警时返回空列表。
    """
    found: list[str] = []

    def add(value: Any, depth: int = 0) -> None:
        nonlocal depth_exceeded
        if depth > max_depth:
            depth_exceeded = True
            return
        if isinstance(value, str):
            text = value.strip()
            if text and text not in found:
                found.append(text)
        elif isinstance(value, (list, tuple)):
            for item in value:
                add(item, depth + 1)
        elif isinstance(value, dict):
            # OCR issues: {"level": "warning", "reason": "..."}
            level = str(value.get("level", "")).lower()
            reason = value.get("reason") or value.get("message") or value.get("text")
            if level == "warning" and reason:
                add(reason, depth + 1)

    # P1-F：参数软边界 clamp 产生的 coercion_warnings 与算法告警统一汇总到顶层 warnings。
    warning_keys = {
        "warnings", "data_warning", "warning", "warnings_display", "coercion_warnings",
    }

    depth_exceeded = False

    def walk(node: Any, depth: int = 0) -> None:
        nonlocal depth_exceeded
        if depth > max_depth:
            depth_exceeded = True
            return
        if isinstance(node, dict):
            for key, value in node.items():
                if key in warning_keys:
                    add(value, depth + 1)
                # issues 只在 OCR/核对结果里收集 warning 级条目，避免把 blocking 当提示。
                elif key == "issues" and isinstance(value, list):
                    for item in value:
                        if isinstance(item, dict) and str(item.get("level", "")).lower() == "warning":
                            add(item.get("reason"), depth + 1)
                else:
                    walk(value, depth + 1)
        elif isinstance(node, (list, tuple)):
            for item in node:
                walk(item, depth + 1)

    walk(executed)
    if depth_exceeded:
        found.append(f"告警递归深度超过上限 {max_depth}，更深层告警未收集，请检查工具返回是否异常嵌套")
    return found


def customer_view_executed(executed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build the LLM customer view; technical fields and tool identity are removed."""
    views: list[dict[str, Any]] = []
    for call in executed:
        view = customer_view_value(call)
        if isinstance(view, dict):
            # Tool identity must not leak, otherwise the LLM repeats the tool name.
            view.pop("id", None)
            view.pop("name", None)
            view.pop("tool", None)
            view.pop("arguments", None)
        views.append(view)
    return views
