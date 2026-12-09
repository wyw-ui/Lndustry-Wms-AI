"""查询类工具结果的确定性中文渲染 + 数字白名单兜底。

设计原则：查询类回答不允许 LLM 做算术或归纳，所有数字必须由 str(value)
逐字照抄工具 JSON；非查询类回答走 LLM 归纳后必须经过数字白名单校验，
出现白名单外数字时直接回退到工具结果原文，绝不让 LLM 二次"修正"。
"""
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
except ImportError:  # 配置不可用时必须仍能确定性渲染
    yaml = None

# 查询类工具确定性渲染；融合推荐工具的结果由工具层仲裁并生成 final_answer，
# 同样不交给 LLM 二次归纳，防止模型把后台与 AI 两套口径并列输出。
QUERY_TOOLS = {"query_inventory", "inventory_summary", "stock_movements", "list_records"}
FINAL_RESULT_TOOLS = {"wms_recommend_putaway", "wms_recommend_pick"}
DEFAULT_QUERY_LIMIT = 50

# 边界感知：不匹配被字母/数字/下划线包裹的数字（如 SKU-01 中的 01），
# 避免把物料编码里的数字当成独立数值参与比对。
_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])-?\d+(?:\.\d+)?(?![A-Za-z0-9_])")


def extract_numbers(text: Any) -> set[str]:
    """抽取文本中所有数字字面量，保留原始写法（如 400.0000、01、-12）。"""
    if text is None:
        return set()
    return {match.group(0) for match in _NUMBER_RE.finditer(str(text))}


def _tool_numbers(executed: list[dict[str, Any]]) -> set[str]:
    return extract_numbers(json.dumps(executed, ensure_ascii=False, default=str))


def _numeric_values(numbers: set[str]) -> set[Decimal]:
    """把数字字面量统一转成 Decimal，用于数值等价匹配。"""
    result: set[Decimal] = set()
    for item in numbers:
        try:
            result.add(Decimal(item))
        except (InvalidOperation, ValueError):
            continue
    return result


def has_hallucinated_number(answer: str, executed: list[dict[str, Any]]) -> bool:
    """双层数字比对：先字符串精确匹配，再 Decimal 数值等价匹配。

    第三级评审修复：
    - 旧逻辑纯字符串比对：工具返回 400.0000、模型回答 400 被误判为幻觉；
    - 新逻辑：字符串精确匹配通过则直接放行；否则用 Decimal 数值等价匹配
      （Decimal('400') == Decimal('400.0000') 成立）；
    - 两层都不通过才判定为幻觉，触发 render_executed_fallback，绝不让 LLM 二次修正。
    """
    answer_numbers = extract_numbers(answer)
    if not answer_numbers:
        return False
    tool_numbers = _tool_numbers(executed)
    # 第一层：字符串精确匹配
    exact_missing = answer_numbers - tool_numbers
    if not exact_missing:
        return False
    # 第二层：Decimal 数值等价匹配
    tool_values = _numeric_values(tool_numbers)
    missing_values = _numeric_values(exact_missing) - tool_values
    return bool(missing_values)


# Deprecated fallback（P1 字段映射外置）：仅在 config/field_labels.yaml 缺失、
# 不可读或 YAML 解析失败时使用。正常运行请以 YAML 为唯一展示层映射来源。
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
    "suggested_headcount": "建议人数",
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
    """测试/多场景测评可用环境变量指向临时 YAML，不污染真实 config。"""
    for env_name in _LABELS_CONFIG_ENVS:
        raw = os.environ.get(env_name)
        if raw and raw.strip():
            path = Path(raw.strip()).expanduser()
            return path if path.is_absolute() else _PROJECT_ROOT / path
    return _DEFAULT_LABELS_PATH


def _load_label_sections(path: Path | None = None) -> dict[str, dict[str, str]] | None:
    """按 mtime+size 缓存加载 YAML；失败返回 None，调用方使用 deprecated fallback。"""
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
    """从显式参数、工具结果信封（result/meta）或环境推断当前适配器。"""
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
    """适配器映射 -> default -> 原键名；配置不可用时才退回 deprecated fallback。"""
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
    """递归拼中文键值；所有标量一律 str(value) 逐字照抄，不生成序号。"""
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
    """把一次工具调用结果渲染成中文可读文本；数字仍逐字来自工具 JSON。"""
    if not isinstance(call, dict):
        return json.dumps(call, ensure_ascii=False, default=str)
    adapter = _resolve_adapter(adapter, call)
    name = str(call.get("name") or "未命名工具")
    result = call.get("result")
    lines = [f"工具：{name}"]
    if not isinstance(result, dict):
        lines.append(f"结果：{_format_value(result, adapter)}")
        return "\n".join(lines)

    for key in ("ok", "error", "count", "meta"):
        if key in result and result[key] is not None:
            lines.append(f"{_label(key, adapter)}：{_format_value(result[key], adapter)}")

    data = result.get("data")
    if isinstance(data, list) and all(isinstance(item, dict) for item in data):
        lines.append("明细：")
        if not data:
            lines.append("无明细条目")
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
    """把工具结果结构化可读化后原样返回，不经过任何模型改写。"""
    adapter = _resolve_adapter(adapter, executed)
    lines = ["工具返回结果（数字逐字照抄，未经模型改写）："]
    for call in executed:
        lines.append(render_tool_readable(call, adapter))
    return "\n".join(lines)


def _first_present(item: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = item.get(key)
        if value is not None and str(value) != "":
            return str(value)
    return None


def _sku_label(item: dict[str, Any]) -> str | None:
    """物料标识：编码 + 名称同时展示。

    业务用户只看得到编码时无法判断是什么物料，必须把名称一起给出。
    兼容两种字段口径：标准语义 sku_code/sku_name，适配器原始 code/name。
    """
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
            # 方向 1/2 这类码值按配置转成中文（入库/出库），客户不需要看数字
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


# ---- 展示层"值"中文化（config/display_values.yaml 唯一真源）----
_DISPLAY_VALUES_PATH = _PROJECT_ROOT / "config" / "display_values.yaml"
_DISPLAY_VALUES_CACHE: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}

# 代码不可用时仍能跑的兜底（正常以 YAML 为准）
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
    """按 mtime+size 缓存加载；失败回退常量（配置不可用不影响回答生成）。"""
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
            return cached[1]
    try:
        raw = _DISPLAY_VALUES_PATH.read_text(encoding="utf-8")
        data = yaml.safe_load(raw) if yaml is not None else None
    except Exception as exc:
        _logger.warning("展示值配置加载失败，使用兜底: %s (%s)", _DISPLAY_VALUES_PATH, exc)
        return _FALLBACK_DISPLAY_VALUES
    if not isinstance(data, dict):
        return _FALLBACK_DISPLAY_VALUES
    with _LABELS_LOCK:
        _DISPLAY_VALUES_CACHE[key] = (stamp, data)
    return data


def _warehouse_names_from_executed(executed: list[dict[str, Any]]) -> dict[str, str]:
    """从工具结果动态收集 warehouse_code -> warehouse_name，优先于静态映射。"""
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


# ---- 回答中的日期时间统一转成中文"年月日时分秒" ----
# 覆盖 ISO8601（含毫秒/时区）、SQL datetime、斜杠日期、纯日期四种写法。
# 注意：单纯日期不补 00 时 00 分 00 秒，避免编造工具结果里不存在的时间。
_DATETIME_RE = re.compile(
    r"(?<!\d)"
    r"(?P<year>\d{4})[-/](?P<month>\d{1,2})[-/](?P<day>\d{1,2})"
    r"(?:[T ](?P<hour>\d{1,2}):(?P<minute>\d{1,2})"
    r"(?::(?P<second>\d{1,2}))?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?"
    r"(?!\d)"
)


def humanize_datetime(text: str) -> str:
    """把回答文本里残留的 ISO/SQL 日期时间换成中文"年月日时分秒"。

    - `2026-12-09T05:01:28` -> `2026年12月09日 05时01分28秒`
    - `2026-12-09 05:01:28` -> `2026年12月09日 05时01分28秒`
    - `2026-12-09`          -> `2026年12月09日`
    数字本身不变（只是换了分隔符），不影响数字白名单校验结果。
    """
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
    """把 LLM 归纳回答里残留的英文状态值/仓库编码换成中文，数字不动。

    只处理三类：
    1) 仓库编码 ck1/ck2 -> 仓库名（动态映射优先，静态兜底）；
    2) warning 前缀 "location_unavailable: 中文解释" -> 只留中文解释；
    3) 独立的英文枚举状态词 -> 中文（词边界，避免误伤业务单号/编码）。
    业务单号（AI-ORD-001 等）、数字、库位编码一律不动。
    """
    cfg = _load_display_values()
    value_labels = dict(cfg.get("value_labels") or {})
    strip_prefixes = list(cfg.get("strip_warning_prefix") or [])
    wh_map = dict(cfg.get("warehouse_codes") or {})
    if executed:
        wh_map = {**wh_map, **_warehouse_names_from_executed(executed)}

    out = str(text or "")

    # 1) 仓库编码：加词边界，只替换独立编码，且后面可跟空格/中文/标点
    for code, name in wh_map.items():
        if not code or not name:
            continue
        out = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(code)}(?![A-Za-z0-9_])", str(name), out)

    # 2) warning 技术前缀：去掉 "xxx: " 只留中文解释
    for prefix in strip_prefixes:
        out = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(prefix)}\s*[:：]\s*", "", out)

    # 3) 独立英文枚举状态词（词边界，大小写不敏感），业务单号不受影响。
    #    长的枚举值优先替换（如 location_unavailable 先于 available），避免子串误伤。
    for en in sorted(value_labels, key=len, reverse=True):
        zh = value_labels[en]
        if not en:
            continue
        out = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(en)}(?![A-Za-z0-9_])", str(zh), out, flags=re.IGNORECASE)

    return out


def _render_list_records(result: dict[str, Any]) -> list[str]:
    """全菜单列表的确定性中文渲染：用工具 meta.labels 映射列名，数字逐字照抄。"""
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


def render_query_answer(
    executed: list[dict[str, Any]], adapter: str | None = None
) -> str | None:
    """本轮全部为成功的查询类工具调用时返回确定性回答，否则返回 None。"""
    if not executed or not all(isinstance(call, dict) for call in executed):
        return None
    adapter = _resolve_adapter(adapter, executed)
    for call in executed:
        if call.get("name") not in QUERY_TOOLS | FINAL_RESULT_TOOLS:
            return None
        result = call.get("result")
        if not isinstance(result, dict) or result.get("ok") is not True:
            return None

    lines: list[str] = []
    for call in executed:
        name = call["name"]
        result = call["result"]
        arguments = call.get("arguments")
        if name == "query_inventory":
            lines.extend(_render_query_inventory(result, arguments, adapter))
        elif name == "inventory_summary":
            lines.extend(_render_inventory_summary(result, adapter))
        elif name == "stock_movements":
            lines.extend(_render_stock_movements(result, arguments, adapter))
        elif name == "list_records":
            lines.extend(_render_list_records(result))
        elif name in FINAL_RESULT_TOOLS:
            meta = result.get("meta") or {}
            final_answer = meta.get("final_answer")
            lines.append(str(final_answer) if final_answer else render_tool_readable(call, adapter))
    return "\n".join(lines)
