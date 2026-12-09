"""全菜单只读查询工具（配置驱动）。

背景：对话式填表已覆盖 28 类菜单的新增/修改，但问答侧只有 3 个库存查询工具，
用户问"有哪些库区""设备列表""列出所有品牌"时会答"没有这个工具"或错选工具。
本模块用 config/entity_catalog.yaml 作为唯一真源，把每类主数据映射为一张真实表，
生成一个通用只读工具 list_records(entity, keyword, limit)。

安全约束（与 SqlAdapter 一致）：
- entity 必须是配置中的 key，不接受任意表名；
- 所有表/列标识符来自配置并经 _ident 白名单校验（正则 ^[A-Za-z_][A-Za-z0-9_]*$）；
- keyword 只用参数化 %s 绑定，绝不拼进 SQL；
- 只读 SELECT，LIMIT 上限受配置约束。
"""
from __future__ import annotations

import logging
import re
import threading
from pathlib import Path
from typing import Any

try:
    import pymysql
    from pymysql.cursors import DictCursor
except ImportError:  # pragma: no cover
    pymysql = None
    DictCursor = None

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

from ..adapters.sql_adapter import _ident
from ..domain.models import ToolResult
from .registry import ToolDefinition, ToolRegistry

_logger = logging.getLogger(__name__)
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_CATALOG_PATH = _PROJECT_ROOT / "config" / "entity_catalog.yaml"
_CACHE: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
_LOCK = threading.Lock()
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _load_catalog() -> dict[str, Any]:
    try:
        stat = _CATALOG_PATH.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        return {}
    with _LOCK:
        cached = _CACHE.get(str(_CATALOG_PATH))
        if cached and cached[0] == stamp:
            return cached[1]
    try:
        data = yaml.safe_load(_CATALOG_PATH.read_text(encoding="utf-8")) if yaml else None
    except Exception as exc:
        _logger.warning("实体目录加载失败: %s", exc)
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("entities"), dict):
        return {}
    with _LOCK:
        _CACHE[str(_CATALOG_PATH)] = (stamp, data)
    return data


def entity_names() -> list[str]:
    return sorted((_load_catalog().get("entities") or {}).keys())


def entity_titles() -> dict[str, str]:
    """form_key -> 中文标题，用于前端下拉与提示。"""
    forms_path = _PROJECT_ROOT / "config" / "form_definitions.yaml"
    titles: dict[str, str] = {}
    try:
        data = yaml.safe_load(forms_path.read_text(encoding="utf-8")) if yaml else None
        for key, form in ((data or {}).get("forms") or {}).items():
            titles[key] = form.get("title", key)
    except Exception:
        pass
    # 未注册为表单但可查询的实体（如物料分类）用 key 兜底
    for key in entity_names():
        titles.setdefault(key, key)
    return titles


def lookup_record(
    entity: str,
    keyword: str,
    connection_kwargs: dict[str, Any],
    limit: int = 10,
) -> dict[str, Any]:
    """按配置查询某类主数据；返回 {columns, labels, rows, count}。

    供 list_records 工具与"修改表单时按编码/名称加载现有值"共用。
    """
    cfg = _load_catalog()
    spec = (cfg.get("entities") or {}).get(entity)
    if not spec:
        raise ValueError(f"不支持的实体类型：{entity}")
    table = str(spec.get("table") or "")
    if not _IDENT_RE.match(table):
        raise ValueError(f"非法表名配置：{table!r}")
    fields = spec.get("fields") or []
    if not fields:
        raise ValueError(f"实体 {entity} 未配置展示字段")

    settings = cfg.get("settings") or {}
    try:
        cap = max(1, int(settings.get("max_rows_cap", 200)))
    except (TypeError, ValueError):
        cap = 200
    limit = max(1, min(int(limit or 50), cap))

    select_parts: list[str] = []
    labels: dict[str, str] = {}
    for field in fields:
        column = str(field.get("column") or "")
        if not _IDENT_RE.match(column):
            raise ValueError(f"非法列名配置：{column!r}")
        select_parts.append(f"`{column}`")
        labels[column] = str(field.get("label") or column)

    database = str(cfg.get("database") or "admin_wms_biz")
    if not _IDENT_RE.match(database):
        raise ValueError(f"非法库名配置：{database!r}")
    sql = f"SELECT {', '.join(select_parts)} FROM `{database}`.`{table}`"
    params: list[Any] = []
    kw = str(keyword or "").strip()
    search_fields = [str(f) for f in (spec.get("search_fields") or []) if _IDENT_RE.match(str(f))]
    if kw and search_fields:
        sql += " WHERE " + " OR ".join(f"`{f}` LIKE %s" for f in search_fields)
        params.extend([f"%{kw}%"] * len(search_fields))
    sql += " LIMIT %s"
    params.append(limit)

    if pymysql is None:  # pragma: no cover
        raise RuntimeError("pymysql 未安装")
    kwargs = dict(connection_kwargs)
    kwargs.setdefault("charset", "utf8mb4")
    kwargs.setdefault("cursorclass", DictCursor)
    connection = pymysql.connect(**kwargs)
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            rows = list(cursor.fetchall())
    finally:
        connection.close()

    clean_rows = [{k: _jsonable(v) for k, v in row.items()} for row in rows]
    return {
        "columns": list(labels.keys()),
        "labels": labels,
        "rows": clean_rows,
        "count": len(clean_rows),
    }


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)  # Decimal/date/datetime 等统一转字符串，避免 JSON 序列化失败


# 表单字段 key（PascalCase）与数据库列（snake_case）的少数不规则映射
_SPECIAL_COLUMNS = {
    "Id": "id", "SkuId": "sku_id", "WarehouseId": "warehouse_id",
    "ZoneId": "zone_id", "AisleId": "aisle_id", "CategoryId": "category_id",
    "BrandId": "brand_id", "DeviceId": "device_id", "MerchantId": "merchant_id",
    "BatchId": "batch_id", "ContainerId": "container_id", "LocationId": "location_id",
    "TargetLocationId": "target_location_id",
    "DeviceCode": "device_code", "DeviceName": "device_name", "DeviceType": "device_type",
    "DeviceIp": "device_ip", "MaintainCycle": "maintain_cycle", "ProtocolType": "protocol_type",
    "StratCode": "strategy_code", "OrderNo": "order_no", "ExpectTime": "expect_time",
    "NeedQc": "need_qc", "QcTime": "qc_time", "MinStock": "min_stock", "MaxStock": "max_stock",
    "BatchNo": "batch_no", "SnCode": "sn_code", "OrderCount": "order_count",
    "MaxOrderCount": "max_order_count", "WaveNo": "wave_no", "PlanTime": "plan_time",
}


def _field_to_column(key: str) -> str:
    """表单 PascalCase 字段 -> 数据库 snake_case 列。"""
    if key in _SPECIAL_COLUMNS:
        return _SPECIAL_COLUMNS[key]
    # 通用转换：DeviceName -> device_name, Priority -> priority
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", key).lower()
    return snake


def _table_columns(
    connection: Any, database: str, table: str
) -> set[str]:
    """读取真实表列名，用于只查询配置白名单里且真实存在的列。"""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s",
            (database, table),
        )
        # 连接使用 DictCursor，取每行第一个值，兼容普通 tuple cursor
        return {
            str(next(iter(row.values())) if isinstance(row, dict) else row[0])
            for row in cursor.fetchall()
        }


def load_existing_values(
    form_key: str, keyword: str, connection_kwargs: dict[str, Any], form: dict[str, Any] | None = None
) -> tuple[dict[str, Any], str]:
    """修改表单时按编码/名称/数字ID加载现有记录，返回 (表单字段字典, 提示信息)。

    与只读问答不同，修改回显必须拿到表单定义里的全部真实列（含明细子表），
    否则单据类表单会因「仓库/明细」为空而反复追问。实现要点：
    - 候选列 = 实体目录展示列 + 搜索列 + 表单字段映射列，全部经 _IDENT_RE 白名单校验；
    - 再用 INFORMATION_SCHEMA 取真实列求交集，避免历史库缺列导致整条 SQL 失败；
    - keyword 为纯数字时额外按 id 精确匹配（单据主键常是雪花 ID）；
    - 明细从 entity_catalog 的 details 配置加载，参数化绑定外键，不拼用户输入。
    """
    titles = entity_titles()
    cfg = _load_catalog()
    entities = cfg.get("entities") or {}
    entity = form_key if form_key in entities else ""
    if not entity:
        return {}, ""
    spec = entities[entity] or {}
    table = str(spec.get("table") or "")
    database = str(cfg.get("database") or "admin_wms_biz")
    if not _IDENT_RE.match(table) or not _IDENT_RE.match(database):
        return {}, ""
    id_field = str(spec.get("id_field") or "id")
    if not _IDENT_RE.match(id_field):
        return {}, ""

    fields = (form or {}).get("fields") or []
    search_fields = [str(f) for f in (spec.get("search_fields") or []) if _IDENT_RE.match(str(f))]
    candidates: list[str] = [id_field]
    for f in spec.get("fields") or []:
        column = str(f.get("column") or "")
        if _IDENT_RE.match(column):
            candidates.append(column)
    candidates.extend(search_fields)
    for field in fields:
        key = str(field.get("key") or "")
        if key and field.get("type") != "detail_list":
            column = _field_to_column(key)
            if _IDENT_RE.match(column):
                candidates.append(column)

    if pymysql is None:  # pragma: no cover
        return {}, "数据库驱动未安装，无法加载现有记录。"
    kwargs = dict(connection_kwargs)
    kwargs.setdefault("charset", "utf8mb4")
    kwargs.setdefault("cursorclass", DictCursor)
    connection = pymysql.connect(**kwargs)
    try:
        actual = _table_columns(connection, database, table)
        columns = list(dict.fromkeys(c for c in candidates if c in actual))
        if not columns:
            return {}, ""

        kw_raw = str(keyword or "").strip()
        kw = kw_raw.lower()
        numeric_id = kw_raw.isdigit() and id_field in actual
        where = ""
        params: list[Any] = []
        if kw_raw:
            if numeric_id:
                where = f" WHERE `{id_field}`=%s"
                params.append(kw_raw)
            elif search_fields:
                usable = [f for f in search_fields if f in actual]
                if usable:
                    where = " WHERE " + " OR ".join(f"`{f}` LIKE %s" for f in usable)
                    params.extend([f"%{kw_raw}%"] * len(usable))
        sql = f"SELECT {', '.join(f'`{c}`' for c in columns)} FROM `{database}`.`{table}`{where} LIMIT 5"
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            rows = [dict(r) for r in cursor.fetchall()]
        if not rows:
            return {}, f"没有找到匹配「{kw_raw}」的{titles.get(entity, entity)}记录，请确认编码/名称或改为新增。"

        row = rows[0]
        if kw:
            for candidate_row in rows:
                if any(str(v or "").strip().lower() == kw for v in candidate_row.values()):
                    row = candidate_row
                    break

        values: dict[str, Any] = {}
        for field in fields:
            key = str(field.get("key") or "")
            if not key or field.get("type") == "detail_list":
                continue
            column = _field_to_column(key)
            if column in row and row[column] is not None:
                values[key] = _jsonable(row[column])
        if id_field in row:
            values["Id"] = row[id_field]

        # 明细子表：把已有明细回显到预览表单，避免修改单据时反复追问明细。
        details_cfg = spec.get("details") or {}
        detail_table = str(details_cfg.get("table") or "")
        fk = str(details_cfg.get("fk") or "")
        if _IDENT_RE.match(detail_table) and _IDENT_RE.match(fk) and row.get(id_field) is not None:
            detail_actual = _table_columns(connection, database, detail_table)
            for field in fields:
                if field.get("type") != "detail_list" or not field.get("key"):
                    continue
                pairs: list[tuple[str, str]] = []
                for item in field.get("item_fields") or []:
                    item_key = str(item.get("key") or "")
                    column = _field_to_column(item_key)
                    if item_key and _IDENT_RE.match(column) and column in detail_actual:
                        pairs.append((column, item_key))
                if not pairs:
                    continue
                detail_sql = (
                    f"SELECT {', '.join(f'`{c}`' for c, _ in pairs)} "
                    f"FROM `{database}`.`{detail_table}` WHERE `{fk}`=%s LIMIT 20"
                )
                with connection.cursor() as cursor:
                    cursor.execute(detail_sql, [row[id_field]])
                    detail_rows = [dict(r) for r in cursor.fetchall()]
                values[str(field["key"])] = [
                    {key: _jsonable(dr[col]) for col, key in pairs if dr.get(col) is not None}
                    for dr in detail_rows
                ]
        return values, f"已加载现有{titles.get(entity, entity)}记录，请核对后修改需要变更的字段。"
    finally:
        connection.close()


def register_entity_tools(
    registry: ToolRegistry, connection_kwargs: dict[str, Any]
) -> ToolRegistry:
    """向现有注册表注册通用只读查询工具；entity 候选值来自配置。"""
    titles = entity_titles()
    names = entity_names()
    entity_desc = "、".join(f"{key}({titles.get(key, key)})" for key in names)

    def list_records(entity: str, keyword: str | None = None, limit: int = 50) -> dict[str, Any]:
        try:
            data = lookup_record(str(entity or ""), keyword or "", connection_kwargs, int(limit or 50))
            return ToolResult(
                ok=True,
                tool="list_records",
                data=data["rows"],
                count=data["count"],
                meta={
                    "entity": entity,
                    "title": titles.get(entity, entity),
                    "columns": data["columns"],
                    "labels": data["labels"],
                },
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="list_records", error=str(exc)).model_dump()

    registry.register(
        ToolDefinition(
            name="list_records",
            description=(
                "查询仓储主数据/单据列表。当用户问'有哪些仓库/库区/库位/巷道/物料/品牌/供应商/批次/设备/"
                "作业策略/编码规则/库存预警/维护记录/波次配置/入库单/出库单/波次/拣货任务/盘点单/序列号'等"
                "任何档案或单据清单时使用本工具。entity 取候选值之一；keyword 可按编码或名称模糊过滤。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "entity": {"type": "string", "description": f"实体类型，候选：{entity_desc}"},
                    "keyword": {"type": "string", "description": "可选的编码/名称关键词，模糊匹配"},
                    "limit": {"type": "integer", "description": "最多返回条数，默认 50，上限 200"},
                },
                "required": ["entity"],
            },
        ),
        list_records,
    )
    return registry
