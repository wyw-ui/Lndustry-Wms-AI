from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sys
import threading
import time
from pathlib import Path
from collections import deque
from contextvars import ContextVar
from datetime import datetime
from decimal import Decimal
from typing import Any, Mapping

import pymysql
from pymysql.cursors import DictCursor

from ..config import AdapterConfig
from .connection_pool import pool_for
from ..domain.models import (
    CheckResult,
    Device,
    FulfillmentOrder,
    InboundReceipt,
    InventoryItem,
    InventorySummary,
    Location,
    LocationOccupancy,
    MaintenanceRecord,
    OutboundOrder,
    OutboundOrderLine,
    Sku,
    StockMovement,
    StockWarning,
    TaskRecord,
    Warehouse,
)
from ..domain.ports import AdapterError, WmsAdapter

logger = logging.getLogger(__name__)

# 由 /chat 请求注入的数据范围；未注入时保持现有服务级查询口径。
query_scope_var: ContextVar[dict[str, Any] | None] = ContextVar("wms_query_scope", default=None)

_TOKEN_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\}")
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MAX_DEPTH = 6

# 数据库健壮性：连接/读超时防止慢查询挂死事件循环；慢查询写日志便于现场告警采集。
_SQL_CONNECT_TIMEOUT = max(1, int(os.environ.get("WMS_SQL_CONNECT_TIMEOUT", "5")))
_SQL_READ_TIMEOUT = max(1, int(os.environ.get("WMS_SQL_READ_TIMEOUT", "30")))
_SQL_SLOW_MS = max(0, int(os.environ.get("WMS_SQL_SLOW_QUERY_MS", "1000")))
# 并发连接上限：每查询新建连接的模式下限制同时打开的 MySQL 连接数，防止突发请求打爆数据库连接数。
_SQL_MAX_CONNECTIONS = max(1, int(os.environ.get("WMS_SQL_MAX_CONNECTIONS", "16")))
_connection_semaphore = threading.BoundedSemaphore(_SQL_MAX_CONNECTIONS)

# 3.3 SQL 指纹审计与驱动层只读白名单（不依赖调用方约定）。
_SQL_FINGERPRINT_LOG: deque[dict[str, Any]] = deque(maxlen=500)
_SQL_FINGERPRINT_LOCK = threading.Lock()
_SQL_FIRST_KEYWORD_RE = re.compile(r"^\s*([A-Za-z]+)\b")
_SQL_LITERAL_RE = re.compile(r"'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|\b\d+(?:\.\d+)?\b")
# SELECT 语义边界：只读不等于「不能加锁、不能读写文件、不能执行 LOAD DATA」。
# 在剥离字面量与注释后的结构上拒绝所有写副作用/行锁子句。
_SQL_FORBIDDEN_CLAUSES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("INTO OUTFILE/DUMPFILE/@var", re.compile(r"\bINTO\b", re.IGNORECASE)),
    ("FOR UPDATE / FOR SHARE", re.compile(r"\bFOR\s+(?:UPDATE|SHARE)\b", re.IGNORECASE)),
    ("LOCK IN SHARE MODE", re.compile(r"\bLOCK\s+IN\s+SHARE\s+MODE\b", re.IGNORECASE)),
    ("LOAD DATA", re.compile(r"\bLOAD\s+DATA\b", re.IGNORECASE)),
)
# 物理只读基线：连接账号仅允许 USAGE + SELECT；任何写/文件/锁表权限一律拒绝。
_READONLY_GRANT_PRIVILEGES = frozenset({"USAGE", "SELECT"})
_GRANT_PRIVILEGES_RE = re.compile(r"^\s*GRANT\s+(.+?)\s+ON\s+", re.IGNORECASE)
# MySQL 8 角色授予行形如 GRANT `readonly_role`@`%` TO `u`@`%`（SHOW GRANTS 默认不展开角色权限）
_ROLE_GRANT_RE = re.compile(
    r"^\s*GRANT\s+((?:`[^`]+`|'[^']+')(?:\s*@\s*(?:`[^`]+`|'[^']+'))?)"
    r"(?:\s*,\s*(?:`[^`]+`|'[^']+')(?:\s*@\s*(?:`[^`]+`|'[^']+'))?)*\s+TO\s+",
    re.IGNORECASE,
)
_ROLE_IDENT_RE = re.compile(r"(`[^`]+`|'[^']+')")
_COLUMN_LEVEL_SELECT_RE = re.compile(r"\bSELECT\s*\([^)]*\)", re.IGNORECASE)
_ENABLED_ROLES_SQL = "SELECT ROLE_NAME FROM information_schema.ENABLED_ROLES"


def _strip_sql_comments_and_literals(sql: str) -> str:
    """剥离字符串字面量、反引号标识符与注释，保留 SQL 结构供首关键字与分号扫描。"""
    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            j = sql.find("\n", i + 2)
            i = n if j < 0 else j + 1
            out.append(" ")
            continue
        if ch == "#":
            j = sql.find("\n", i + 1)
            i = n if j < 0 else j + 1
            out.append(" ")
            continue
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            # MySQL 可执行注释 /*!50000 ... */ 会被服务端当成 SQL 执行，
            # 不能按普通注释剥离，必须在词法层直接拒绝（纵深防御第一层）。
            if i + 2 < n and sql[i + 2] == "!":
                raise AdapterError("SQL 可执行注释 /*! ... */ 拒绝执行（只读白名单）")
            j = sql.find("*/", i + 2)
            i = n if j < 0 else j + 2
            out.append(" ")
            continue
        if ch in ("'", '"', "`"):
            quote = ch
            i += 1
            while i < n:
                if sql[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if sql[i] == quote:
                    if i + 1 < n and sql[i + 1] == quote:
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(" ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def sql_fingerprint(sql: str) -> dict[str, str]:
    """规范化 SQL 指纹（去字面量、保留结构），用于审计与结构突变检测。"""
    normalized = _SQL_LITERAL_RE.sub("?", str(sql or ""))
    normalized = re.sub(r"\s+", " ", normalized).strip().lower()
    return {
        "normalized": normalized,
        "sha256": hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
    }


def _assert_read_only_sql(sql: str, query_name: str) -> dict[str, str]:
    """驱动层只读强制：仅允许单条无副作用 SELECT，拒绝多语句、行锁与文件读写子句。"""
    text = str(sql or "")
    structural = _strip_sql_comments_and_literals(text).strip()
    match = _SQL_FIRST_KEYWORD_RE.match(structural)
    keyword = (match.group(1) if match else "").upper()
    if keyword != "SELECT":
        logger.warning("SQL 只读白名单拒绝: query=%s keyword=%s", query_name, keyword or "EMPTY")
        raise AdapterError(f"SQL 只读白名单拒绝执行（query={query_name}，仅允许 SELECT）")
    for label, pattern in _SQL_FORBIDDEN_CLAUSES:
        if pattern.search(structural):
            logger.warning("SQL 只读语义边界拒绝: query=%s clause=%s", query_name, label)
            raise AdapterError(
                f"SQL 只读白名单拒绝执行（query={query_name}，禁止 {label}）"
            )
    statements = [part.strip() for part in structural.split(";") if part.strip()]
    if len(statements) > 1:
        logger.warning("SQL 多语句拒绝: query=%s statements=%s", query_name, len(statements))
        raise AdapterError(f"SQL 多语句拒绝执行（query={query_name}）")
    return sql_fingerprint(text)


def _allow_privileged_sql_account() -> bool:
    """显式风险豁免：仅限离线样例库/过渡环境；生产默认 false（SELECT-only 强制）。"""
    return os.environ.get("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", "").strip().lower() in {
        "1", "true", "yes",
    }


# 离线样例库豁免的机器强制入口白名单：仅 pytest 与本地回测脚本，不含任何服务启动入口（uvicorn 等）
_OFFLINE_SAMPLE_ENTRYPOINTS = frozenset({"pytest", "py.test", "algorithm_backtest.py"})


def _offline_sample_db_entrypoint() -> str:
    """返回离线样例库豁免成立的入口标识；任一机器可查条件不满足即返回空串（拒绝豁免）。"""
    if os.environ.get("WMS_OFFLINE_SAMPLE_DB", "").strip().lower() not in {"1", "true", "yes"}:
        return ""
    if os.environ.get("WMS_ENV", "").strip().lower() != "test":
        return ""
    entry = Path(sys.argv[0]).name.lower()
    stem = entry.split(".")[0]
    if stem in {"pytest", "py.test"}:
        return "pytest"
    if stem == "algorithm_backtest":
        return "algorithm_backtest"
    # python -m pytest 的入口为 pytest/__main__.py，仅同时存在 pytest 运行标记时放行
    if stem == "__main__" and "PYTEST_CURRENT_TEST" in os.environ:
        return "pytest"
    return ""


def _offline_sample_db_mode() -> bool:
    """离线样例库/测试标记：WMS_ENV=test + 白名单入口 + 显式开关三者同时成立才生效。"""
    return bool(_offline_sample_db_entrypoint())


def enforce_single_account_sql_readonly() -> None:
    """单账号启动硬门禁：唯一共享账号形态下禁止提权豁免，启动即失败而非仅写 WARNING。

    现场所有人共用同一个数据库凭据，开启 WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT 会让所有查询
    运行在同一提权凭据上，应用层白名单成为唯一防线且无账号级隔离兜底。
    离线样例库豁免不是软约定：必须同时满足 WMS_OFFLINE_SAMPLE_DB=1、WMS_ENV=test、
    且进程入口为 pytest 或 scripts/algorithm_backtest.py；生产进程误设即拒绝启动。
    """
    if not _allow_privileged_sql_account() or _offline_sample_db_mode():
        return
    from ..release_gate import _auth_scope
    mode = str(_auth_scope().get("auth_mode") or "single_service_account").lower()
    raise RuntimeError(
        f"单账号启动拒绝：auth_mode={mode} 下禁止 WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT=1；"
        "所有人共用唯一数据库凭据，提权豁免将导致应用层白名单成为唯一防线。"
        "离线样例库豁免须同时满足 WMS_OFFLINE_SAMPLE_DB=1、WMS_ENV=test 且进程入口为 "
        f"pytest 或 scripts/algorithm_backtest.py（当前 WMS_ENV="
        f"{os.environ.get('WMS_ENV', '(未设置)')}, entry={Path(sys.argv[0]).name}）；"
        "请为唯一账号配置全表 SELECT-only 并关闭该开关"
    )


def _grant_lines(connection: Any, sql: str) -> list[str] | None:
    """执行授权查询并返回 GRANT 语句行；不可执行时返回 None（无法验证）。"""
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, ())
            rows = cursor.fetchall() or []
    except Exception as exc:
        logger.warning("只读账号校验失败: 授权查询不可执行 (%s): %s", type(exc).__name__, sql[:80])
        return None
    lines: list[str] = []
    for row in rows:
        if isinstance(row, dict):
            line = next(iter(row.values()), "")
        elif isinstance(row, (tuple, list)):
            line = row[0] if row else ""
        else:
            line = row
        text = str(line or "").strip()
        if text:
            lines.append(text)
    return lines


def _parse_grant_lines(lines: list[str]) -> tuple[list[str], list[str]]:
    """区分权限行与角色授予行；存在无法解析的授权语句时 fail-closed。"""
    privileges: list[str] = []
    roles: list[str] = []
    for line in lines:
        if _GRANT_PRIVILEGES_RE.match(line):
            privileges.append(line)
            continue
        role_match = _ROLE_GRANT_RE.match(line)
        if role_match:
            # GRANT `role`@`%`, 'r2'@'%' TO ...：逐个角色提取纯角色名（丢弃 host 部分）
            for segment in role_match.group(1).split(","):
                ident = _ROLE_IDENT_RE.match(segment.strip())
                if ident:
                    roles.append(ident.group(1)[1:-1].replace("``", "`").replace("''", "'"))
            continue
        logger.warning("只读账号校验失败: 无法解析授权语句")
        raise AdapterError("只读账号校验失败（存在无法解析的授权语句），拒绝连接")
    return privileges, roles


def _assigned_role_names(connection: Any, default_roles: list[str]) -> tuple[list[str], bool]:
    """展开 MySQL 8 角色继承：读取 ENABLED_ROLES 并合并 SHOW GRANTS 声明的授予角色。"""
    enabled = _grant_lines(connection, _ENABLED_ROLES_SQL)
    if enabled is None:
        return [], False
    names = [str(name).strip() for name in enabled if str(name).strip()]
    for role in default_roles:
        if role not in names:
            names.append(role)
    return names, True


_ROLE_HASH_PREFIX_LEN = 12
_ROLE_DIAGNOSTIC_LOCK = threading.Lock()
_ROLE_DIAGNOSTIC_MAP: list[dict[str, str]] = []


def role_hash_prefix(name: str) -> str:
    """角色名诊断哈希前缀：供现场按候选角色名离线核对，不对外暴露命名结构。"""
    return hashlib.sha256(f"wms-role:{name}".encode("utf-8")).hexdigest()[:_ROLE_HASH_PREFIX_LEN]


def role_diagnostic_map() -> list[dict[str, str]]:
    """内部诊断映射（仅进程内/可选审计文件，不进入对外错误响应）。"""
    with _ROLE_DIAGNOSTIC_LOCK:
        return list(_ROLE_DIAGNOSTIC_MAP)


def _diagnose_roles(role_names: list[Any]) -> list[str]:
    """生成脱敏角色哈希前缀，并把完整角色名仅留存于内部诊断映射。"""
    clean = [str(name) for name in role_names if re.fullmatch(r"[A-Za-z0-9_]+", str(name))]
    prefixes: list[str] = []
    with _ROLE_DIAGNOSTIC_LOCK:
        for name in clean:
            prefix = role_hash_prefix(name)
            prefixes.append(prefix)
            entry = {"role_hash_prefix": prefix, "role_name_internal": name}
            if entry not in _ROLE_DIAGNOSTIC_MAP:
                _ROLE_DIAGNOSTIC_MAP.append(entry)
    # 服务端日志只写前缀，不把角色命名结构带入对外可见的响应或常规日志
    logger.warning("角色继承展开失败诊断（内部映射可反查）: attempted_role_hashes=%s", prefixes)
    audit_path = os.environ.get("WMS_ROLE_DIAGNOSTIC_MAP", "").strip()
    if audit_path:
        try:
            target = Path(audit_path).expanduser()
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as handle:
                for entry in _ROLE_DIAGNOSTIC_MAP:
                    handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            logger.warning("角色诊断内部映射落盘失败，仅保留进程内映射")
    return prefixes


def _assert_readonly_grants(connection: Any) -> None:
    """物理只读基线：在连接初始化时执行 SHOW GRANTS，账号非全表 SELECT-only 默认 fail-closed。

    应用层扫描器是第二层加固，不能替代数据库账号权限；无法验证（SHOW GRANTS 失败/空/
    不可解析/列级授权/角色继承无法展开）始终拒绝。仅当显式设置
    WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT 时允许已知写权限或列级受限账号连接并写 WARNING
    披露「应用层白名单为唯一防线，不得用于生产放行」。
    """
    lines = _grant_lines(connection, "SHOW GRANTS")
    if lines is None:
        raise AdapterError("只读账号校验失败（无法验证 SELECT-only 权限），拒绝连接")
    if not lines:
        raise AdapterError("只读账号校验失败（无授权记录），拒绝连接")
    privilege_lines, assigned_roles = _parse_grant_lines(lines)
    role_expansion_failed = False
    attempted_role_names: list[str] = []
    # MySQL 8 SHOW GRANTS 不自动展开角色继承权限：仅在账号无直接 SELECT 时尝试展开，
    # 展开失败保持保守 fail-closed，并明确区分「确实无 SELECT」与「角色权限无法展开验证」。
    if not any(_GRANT_PRIVILEGES_RE.match(ln).group(1).upper().startswith("SELECT") for ln in privilege_lines):
        role_names, roles_readable = _assigned_role_names(connection, assigned_roles) if assigned_roles else ([], True)
        # 纯标识符筛查：仅用于内部诊断映射，对外只输出哈希前缀
        attempted_role_names = [str(name) for name in role_names if re.fullmatch(r"[A-Za-z0-9_]+", str(name))]
        if role_names:
            quoted = ", ".join(f"`{name.replace('`', '``')}`" for name in role_names)
            expanded = _grant_lines(connection, f"SHOW GRANTS FOR CURRENT_USER() USING {quoted}")
            if expanded is None:
                role_expansion_failed = True
            else:
                extra_priv, _ = _parse_grant_lines(expanded)
                privilege_lines = privilege_lines + extra_priv
        elif not roles_readable or assigned_roles:
            role_expansion_failed = True

    select_priv_present = False
    column_level_select = False
    for line in privilege_lines:
        match = _GRANT_PRIVILEGES_RE.match(line)
        if not match:
            raise AdapterError("只读账号校验失败（存在无法解析的授权语句），拒绝连接")
        priv_expr = match.group(1)
        # 列级 SELECT 仅覆盖部分列：不能作为「全表物理只读」的证据，默认拒绝、豁免时披露
        if _COLUMN_LEVEL_SELECT_RE.search(priv_expr):
            column_level_select = True
        priv_list = re.sub(r"\([^)]*\)", " ", priv_expr)
        for raw_priv in priv_list.split(","):
            priv = raw_priv.strip().upper()
            if priv == "SELECT":
                select_priv_present = True
            if priv not in _READONLY_GRANT_PRIVILEGES:
                if not _allow_privileged_sql_account():
                    logger.warning("只读账号校验失败: 检测到非只读权限 %s", priv)
                    raise AdapterError("只读账号校验失败（连接账号非 SELECT-only），拒绝连接")
                logger.warning(
                    "只读账号基线已显式豁免：连接账号含 %s 权限，应用层 SQL 白名单为唯一防线，"
                    "禁止以该账号宣称物理只读或用于生产放行；offline_sample_entrypoint=%s",
                    priv, _offline_sample_db_entrypoint() or "(none)",
                )
    if column_level_select and not _allow_privileged_sql_account():
        logger.warning("只读账号校验失败: 检测到列级 SELECT 授权，无法证明全表物理只读")
        raise AdapterError(
            "只读账号校验失败（列级 SELECT 仅覆盖部分列，无法证明全表物理只读），拒绝连接"
        )
    if column_level_select:
        logger.warning(
            "只读账号基线已显式豁免：列级 SELECT 仅覆盖部分列，应用层 SQL 白名单为唯一防线，"
            "禁止以该账号宣称全表物理只读或用于生产放行；offline_sample_entrypoint=%s",
            _offline_sample_db_entrypoint() or "(none)",
        )
    # 显式豁免允许已知全权账号连接（已写 WARNING 披露应用层白名单为唯一防线）
    if _allow_privileged_sql_account():
        return
    if not select_priv_present:
        if role_expansion_failed:
            role_hashes = _diagnose_roles(attempted_role_names)
            roles_hint = f"；attempted_role_hashes={role_hashes}" if role_hashes else ""
            raise AdapterError(
                "只读账号校验失败（权限可能经角色继承获得但无法展开验证，保守拒绝连接；"
                f"请为账号显式授予全表 SELECT 或可展开的只读角色{roles_hint}；"
                "完整角色名仅存内部诊断映射，可用 role_hash_prefix() 离线核对）"
            )
        if assigned_roles:
            raise AdapterError(
                "只读账号校验失败（角色继承权限已展开验证，但账号仍无全表 SELECT 权限），拒绝连接"
            )
        raise AdapterError("只读账号校验失败（连接账号无 SELECT 权限），拒绝连接")


def sql_fingerprint_log() -> list[dict[str, Any]]:
    with _SQL_FINGERPRINT_LOCK:
        return list(_SQL_FINGERPRINT_LOG)


def last_sql_fingerprint() -> dict[str, Any] | None:
    with _SQL_FINGERPRINT_LOCK:
        return _SQL_FINGERPRINT_LOG[-1] if _SQL_FINGERPRINT_LOG else None


def _connection_kwargs(base: Mapping[str, Any]) -> dict[str, Any]:
    """复制连接参数、注入超时并强制关闭 CLIENT.MULTI_STATEMENTS（驱动层只读加固）。"""
    kwargs = dict(base)
    kwargs.setdefault("charset", "utf8mb4")
    kwargs.setdefault("cursorclass", DictCursor)
    kwargs.setdefault("connect_timeout", _SQL_CONNECT_TIMEOUT)
    kwargs.setdefault("read_timeout", _SQL_READ_TIMEOUT)
    kwargs.setdefault("write_timeout", _SQL_READ_TIMEOUT)
    multi_mask = int(pymysql.constants.CLIENT.MULTI_STATEMENTS)
    try:
        client_flag = int(kwargs.get("client_flag") or 0)
    except (TypeError, ValueError) as exc:
        raise AdapterError("非法 client_flag，拒绝可能启用多语句的连接") from exc
    if client_flag & multi_mask:
        raise AdapterError("连接参数禁止启用 CLIENT.MULTI_STATEMENTS（只读白名单）")
    kwargs["client_flag"] = client_flag & ~multi_mask
    return kwargs


def _ident(name: str) -> str:
    if not _IDENT_RE.match(str(name)):
        raise AdapterError(f"非法标识符: {name!r}")
    return f"`{name}`"


def _empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _dec(value: Any) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _decision_timezone():
    """统一决策时区：与算法层 WMS_DECISION_TIMEZONE 保持一致。"""
    name = os.environ.get("WMS_DECISION_TIMEZONE", "").strip()
    if not name:
        return None
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:  # noqa: BLE001
        return None


def _datetime_or_none(value: Any) -> datetime | None:
    """把 DB 时间字符串清洗成朴素 datetime，并按决策时区归一化日切口径。

    夜班跨日场景：DB 存的是本机时区字符串，直接当决策时区日期会导致样本边界漂移。
    这里对带 tzinfo 的值按配置时区转换后去 tzinfo；朴素值视为已在决策时区。
    """
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None
    tz = _decision_timezone()
    if tz is not None:
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(tz)
        parsed = parsed.replace(tzinfo=None)
    elif parsed.tzinfo is not None:
        parsed = parsed.replace(tzinfo=None)
    return parsed


def _dec_or_none(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


class SqlAdapter(WmsAdapter):

    def __init__(self, config: AdapterConfig, connection_kwargs: Mapping[str, Any] | None = None):
        self.config = config
        self.connection_kwargs: dict[str, Any] = dict(
            connection_kwargs if connection_kwargs is not None else config.connection_kwargs(os.environ)
        )


    def _alias(self, entity: str) -> str:
        return f"t_{entity}"

    def _qualified_table(self, entity: str) -> str:
        table = self.config.tables.get(entity)
        if not table:
            raise AdapterError(f"适配器 {self.config.name} 未映射实体 {entity!r}")
        return f"{_ident(self.config.database)}.{_ident(table)}"

    def _column(self, entity: str, field: str) -> str:
        columns = self.config.columns.get(entity, {})
        column = columns.get(field)
        if not column:
            raise AdapterError(f"适配器 {self.config.name} 未映射字段 {entity}.{field}")
        _ident(column)
        return column

    def _resolve(self, template: str, depth: int = 0) -> str:
        if depth > _MAX_DEPTH:
            raise AdapterError("派生字段递归层级过深")

        def replace(match: re.Match[str]) -> str:
            entity, field = match.group(1), match.group(2)
            if entity == "derived":
                expression = self.config.derived.get(field)
                if not expression:
                    raise AdapterError(f"未定义派生字段 {field}")
                return self._resolve(expression, depth + 1)
            column = self._column(entity, field)
            return f"{self._alias(entity)}.{_ident(column)}"

        resolved = _TOKEN_RE.sub(replace, template)
        leftover = _TOKEN_RE.search(resolved)
        if leftover:
            raise AdapterError(
                f"模板仍含未解析字段 {{{leftover.group(1)}.{leftover.group(2)}}}，请检查配置拼写"
            )
        return resolved

    def build_sql(self, query_name: str, filters: Mapping[str, Any] | None = None) -> tuple[str, list[Any]]:
        spec = self.config.queries.get(query_name)
        if not spec:
            raise AdapterError(f"适配器 {self.config.name} 未定义查询 {query_name!r}")
        filters = dict(filters or {})

        select_spec: dict[str, Any] = spec.get("select", {})
        base = spec.get("from")
        if not base:
            base = next((e for e in select_spec if e in self.config.tables), None)
        if not base:
            raise AdapterError(f"查询 {query_name} 缺少基础实体")

        select_parts: list[str] = []
        for entity, fields in select_spec.items():
            if entity == "aggregate":
                for output, expression in fields.items():
                    select_parts.append(f"{self._resolve(str(expression))} AS {_ident(output)}")
            elif entity == "derived":
                for field in fields:
                    select_parts.append(
                        f"{self._resolve('{derived.' + field + '}')} AS {_ident('derived__' + field)}"
                    )
            else:
                for field in fields:
                    column = self._column(entity, field)
                    output = f"{entity}__{field}"
                    _ident(output)
                    select_parts.append(f"{self._alias(entity)}.{_ident(column)} AS {_ident(output)}")

        if not select_parts:
            raise AdapterError(f"查询 {query_name} 没有选择字段")

        sql = (
            f"SELECT {', '.join(select_parts)} "
            f"FROM {self._qualified_table(base)} AS {self._alias(base)}"
        )

        for join_name in spec.get("joins", []):
            join = self.config.joins.get(join_name)
            if not join:
                raise AdapterError(f"未定义关联 {join_name}")
            left, right = join["left"], join["right"]
            left_col = self._column(left, join["left_column"])
            right_col = self._column(right, join["right_column"])
            sql += (
                f" LEFT JOIN {self._qualified_table(right)} AS {self._alias(right)}"
                f" ON {self._alias(left)}.{_ident(left_col)} = {self._alias(right)}.{_ident(right_col)}"
            )

        params: list[Any] = []
        conditions: list[str] = []
        for item in spec.get("where", []):
            required = item.get("required", [])
            if any(_empty(filters.get(key)) for key in required):
                continue
            conditions.append(self._resolve(str(item["template"])))
            for key in item.get("params", []):
                params.append(filters.get(key))
        # 数据权限：请求注入仓库白名单时，按仓库维度收窄查询；无仓库维度的查询拒绝执行。
        # 不允许出现“带了身份却仍能跨仓查全量”的静默越权。
        scope = query_scope_var.get() or {}
        # 只要注入方显式携带 warehouse_codes（哪怕空列表），就必须按白名单过滤；
        # 只有键缺失/None 才表示未启用数据范围（服务级全仓查询）。
        if "warehouse_codes" in scope and scope.get("warehouse_codes") is not None:
            scoped_codes = [
                str(code).strip()
                for code in (scope.get("warehouse_codes") or [])
                if str(code).strip()
            ]
            if not scoped_codes:
                raise AdapterError(
                    f"查询 {query_name} 的仓库数据范围为空白名单，已拒绝执行"
                )
            select_spec = spec.get("select") or {}
            joins = [str(item) for item in (spec.get("joins") or [])]
            has_warehouse = (
                "warehouse" in select_spec
                or any("warehouse" in item for item in joins)
                or str(base) == "warehouse"
            )
            if not has_warehouse:
                raise AdapterError(
                    f"查询 {query_name} 未配置仓库维度，无法应用数据权限过滤，已拒绝执行"
                )
            placeholders = ", ".join(["%s"] * len(scoped_codes))
            conditions.append(
                f"{self._resolve('{warehouse.code}')} IN ({placeholders})"
            )
            params.extend(scoped_codes)

        if conditions:
            sql += " WHERE " + " AND ".join(conditions)

        order_parts: list[str] = []
        for item in spec.get("order_by", []):
            direction = str(item.get("direction", "ASC")).upper()
            if direction not in {"ASC", "DESC"}:
                raise AdapterError(f"非法排序方向: {direction}")
            order_parts.append(f"{self._resolve(str(item['field']))} {direction}")
        if order_parts:
            sql += " ORDER BY " + ", ".join(order_parts)

        limit_spec = spec.get("limit")
        if limit_spec:
            param_name = limit_spec["param"]
            raw = filters.get(param_name, limit_spec.get("default", 50))
            try:
                limit = int(raw)
            except (TypeError, ValueError) as exc:
                raise AdapterError(f"非法 limit 参数: {raw!r}") from exc
            limit = max(1, min(limit, int(limit_spec.get("max", 200))))
            sql += " LIMIT %s"
            params.append(limit)

        return sql, params


    def _fetchall(self, query_name: str, filters: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
        sql, params = self.build_sql(query_name, filters)
        fp = _assert_read_only_sql(sql, query_name)
        with _SQL_FINGERPRINT_LOCK:
            _SQL_FINGERPRINT_LOG.append({
                "query": query_name,
                "sha256": fp["sha256"],
                "normalized": fp["normalized"],
                "param_count": len(params),
            })
        logger.info("SQL 指纹审计: query=%s sha256=%s", query_name, fp["sha256"])
        kwargs = _connection_kwargs(self.connection_kwargs)
        pool = pool_for(kwargs)
        with _connection_semaphore:
            connection = None
            try:
                if pool is not None:
                    connection = pool.acquire()
                else:
                    connection = pymysql.connect(**kwargs)
            except Exception as exc:
                # P2 信息泄露防护：底层异常文本可能含主机/库名/SQL 片段；详细写入日志，
                # 对外只暴露错误类别，不回显底层文本。
                logger.warning("数据源连接失败(query=%s): %s: %s", query_name, type(exc).__name__, exc)
                raise AdapterError(
                    f"连接数据源失败（{type(exc).__name__}），请检查数据源配置或联系管理员"
                ) from exc
            try:
                _assert_readonly_grants(connection)
                with connection.cursor() as cursor:
                    started = time.perf_counter()
                    try:
                        cursor.execute(sql, params)
                        rows = list(cursor.fetchall())
                    finally:
                        elapsed_ms = (time.perf_counter() - started) * 1000
                        if elapsed_ms >= _SQL_SLOW_MS:
                            logger.warning(
                                "慢查询告警: 查询=%s 耗时=%.0fms 阈值=%dms 参数个数=%d",
                                query_name, elapsed_ms, _SQL_SLOW_MS, len(params),
                            )
                    return rows
            except AdapterError:
                raise
            except Exception as exc:
                # P2 信息泄露防护：底层异常（表名/字段/SQL 片段）只进日志，不回显给 LLM/前端。
                logger.warning("查询执行失败(query=%s): %s: %s", query_name, type(exc).__name__, exc)
                raise AdapterError(
                    f"查询 {query_name} 执行失败（{type(exc).__name__}），请核对查询条件或联系管理员"
                ) from exc
            finally:
                if pool is not None:
                    pool.release(connection)
                else:
                    connection.close()


    def query_inventory(
        self,
        sku_code: str | None = None,
        warehouse_code: str | None = None,
        limit: int = 50,
    ) -> list[InventoryItem]:
        rows = self._fetchall(
            "query_inventory",
            {"sku_code": sku_code, "warehouse_code": warehouse_code, "limit": limit},
        )
        return [
            InventoryItem(
                sku_id=int(row["inventory__sku_id"]),
                sku_code=_text(row.get("sku__code")),
                sku_name=_text(row.get("sku__name")),
                warehouse_id=int(row["inventory__warehouse_id"]),
                warehouse_code=_text(row.get("warehouse__code")),
                warehouse_name=_text(row.get("warehouse__name")),
                on_hand_qty=_dec(row.get("inventory__qty")),
                frozen_qty=_dec(row.get("inventory__frozen_qty")),
                locked_qty=_dec(row.get("inventory__locked_qty")),
                available_qty=_dec(row.get("derived__available_qty")),
                unit=_text(row.get("sku__unit")) or None,
            )
            for row in rows
        ]

    def inventory_summary(
        self,
        sku_code: str | None = None,
        warehouse_code: str | None = None,
    ) -> InventorySummary:
        rows = self._fetchall(
            "inventory_summary",
            {"sku_code": sku_code, "warehouse_code": warehouse_code},
        )
        if not rows:
            raise AdapterError(
                "查询 inventory_summary 未返回任何行；聚合查询正常应返回一行，"
                "请检查 SQL 配置或数据源状态（禁止以零值代替缺失结果）"
            )
        row = rows[0]
        return InventorySummary(
            total_items=int(row.get("total_items") or 0),
            total_skus=int(row.get("total_skus") or 0),
            total_warehouses=int(row.get("total_warehouses") or 0),
            on_hand_qty=_dec(row.get("on_hand_qty")),
            frozen_qty=_dec(row.get("frozen_qty")),
            locked_qty=_dec(row.get("locked_qty")),
            available_qty=_dec(row.get("available_qty")),
        )

    def stock_movements(
        self,
        sku_code: str | None = None,
        since: datetime | None = None,
        limit: int = 50,
    ) -> list[StockMovement]:
        rows = self._fetchall(
            "stock_movements",
            {"sku_code": sku_code, "since": since, "limit": limit},
        )
        enum_spec = self.config.enums.get("movement_type") or {}
        enum_field = str(enum_spec.get("field", ""))
        enum_values = {str(k): v for k, v in (enum_spec.get("values") or {}).items()}

        result: list[StockMovement] = []
        for row in rows:
            raw_type = row.get(f"inventory_history__{enum_field}") if enum_field else None
            movement_type = enum_values.get(str(raw_type)) if raw_type is not None else None
            result.append(
                StockMovement(
                    id=int(row["inventory_history__id"]),
                    sku_id=int(row["inventory_history__sku_id"]),
                    sku_code=_text(row.get("sku__code")) or None,
                    sku_name=_text(row.get("sku__name")) or None,
                    warehouse_id=row.get("inventory_history__warehouse_id"),
                    location_code=_text(row.get("inventory_history__location_code")) or None,
                    movement_type=movement_type,
                    direction=row.get("inventory_history__direction"),
                    quantity=_dec(row.get("inventory_history__change_qty")),
                    biz_no=_text(row.get("inventory_history__biz_no")) or None,
                    occurred_at=_datetime_or_none(row.get("inventory_history__create_time")),
                )
            )
        return result

    def list_warehouses(self) -> list[Warehouse]:
        rows = self._fetchall("list_warehouses", {})
        return [
            Warehouse(
                id=int(row["warehouse__id"]),
                code=_text(row.get("warehouse__code")),
                name=_text(row.get("warehouse__name")),
                type=row.get("warehouse__type"),
            )
            for row in rows
        ]

    def list_skus(self, sku_code: str | None = None, limit: int = 200) -> list[Sku]:
        rows = self._fetchall("list_skus", {"sku_code": sku_code, "limit": limit})
        return [
            Sku(
                id=int(row["sku__id"]),
                code=_text(row.get("sku__code")),
                name=_text(row.get("sku__name")),
                category_id=row.get("sku__category_id"),
                unit=_text(row.get("sku__unit")) or None,
                weight=_dec_or_none(row.get("sku__weight")),
                length=_dec_or_none(row.get("sku__length")),
                width=_dec_or_none(row.get("sku__width")),
                height=_dec_or_none(row.get("sku__height")),
                shelf_life_days=row.get("sku__shelf_life_days"),
            )
            for row in rows
        ]

    def list_locations(
        self, warehouse_code: str | None = None, limit: int = 500
    ) -> list[Location]:
        rows = self._fetchall(
            "list_locations", {"warehouse_code": warehouse_code, "limit": limit}
        )
        return [
            Location(
                id=int(row["location__id"]),
                code=_text(row.get("location__code")),
                warehouse_id=int(row["location__warehouse_id"]),
                zone_id=row.get("location__zone_id"),
                row_no=row.get("location__row_no"),
                col_no=row.get("location__col_no"),
                layer_no=row.get("location__layer_no"),
                location_type=_text(row.get("location__location_type")) or None,
                max_weight=_dec_or_none(row.get("location__max_weight")),
                max_volume=_dec_or_none(row.get("location__max_volume")),
                status=_text(row.get("location__status")) or None,
                zone_type=row.get("zone__type"),
            )
            for row in rows
        ]

    def location_occupancy(self, limit: int = 500) -> list[LocationOccupancy]:
        rows = self._fetchall("location_occupancy", {"limit": limit})
        return [
            LocationOccupancy(
                location_id=int(row["container_content__location_id"]),
                sku_id=int(row["container_content__sku_id"]),
                quantity=_dec(row.get("container_content__quantity")),
                locked_quantity=_dec(row.get("container_content__locked_quantity")),
            )
            for row in rows
            if row.get("container_content__location_id")
        ]

    def wave_pick_locations(self, wave_no: str, limit: int = 500) -> list[str]:
        if "wave_pick_locations" not in self.config.queries:
            return []
        rows = self._fetchall(
            "wave_pick_locations", {"wave_no": wave_no, "limit": limit}
        )
        codes = {
            code
            for code in (
                _text(row.get("pick_task_detail__location_code")).strip() for row in rows
            )
            if code and code != "0"
        }
        return sorted(codes)

    def sku_stock_location(self, sku_id: int, warehouse_id: int | None = None) -> str | None:
        """按物料+仓库取真实库存所在库位，只取有可用量且有坐标的记录。"""
        if "sku_stock_locations" not in self.config.queries:
            return None
        rows = self._fetchall(
            "sku_stock_locations",
            {"sku_id": sku_id, "warehouse_id": warehouse_id, "limit": 5},
        )
        for row in rows:
            code = _text(row.get("location__code")).strip()
            if code and code != "0":
                return code
        return None

    def pending_outbound_orders(
        self, warehouse_code: str | None = None, limit: int = 200
    ) -> list[OutboundOrder]:
        rows = self._fetchall(
            "pending_outbound_orders",
            {"warehouse_code": warehouse_code, "limit": limit},
        )
        orders: dict[int, OutboundOrder] = {}
        seen_lines: dict[int, set[tuple[Any, ...]]] = {}
        # 未成波订单没有拣货任务，库位从真实库存占用表补位；按物料+仓库缓存避免逐行查库。
        stock_location_cache: dict[tuple[int, int | None], str | None] = {}
        for row in rows:
            order_id = int(row["outbound_order__id"])
            if order_id not in orders:
                orders[order_id] = OutboundOrder(
                    id=order_id,
                    order_no=_text(row.get("outbound_order__order_no")),
                    warehouse_id=row.get("outbound_order__warehouse_id"),
                    warehouse_code=_text(row.get("warehouse__code")) or None,
                    status=row.get("outbound_order__status"),
                    priority=row.get("outbound_order__priority"),
                    plan_time=row.get("outbound_order__plan_time"),
                    carrier_code=_text(row.get("outbound_order__carrier_code")) or None,
                )
                seen_lines[order_id] = set()
            sku_id = row.get("outbound_order_detail__sku_id")
            if sku_id is None:
                continue
            location_code = _text(row.get("pick_task_detail__location_code")) or None
            if location_code in {"0", ""}:
                location_code = None
            location_source = "pick_task_detail" if location_code else None
            if not location_code:
                cache_key = (int(sku_id), orders[order_id].warehouse_id)
                if cache_key not in stock_location_cache:
                    stock_location_cache[cache_key] = self.sku_stock_location(
                        int(sku_id), orders[order_id].warehouse_id
                    )
                location_code = stock_location_cache[cache_key]
                location_source = "container_content" if location_code else "unavailable"
            key = (
                int(sku_id),
                str(row.get("outbound_order_detail__expect_qty")),
                location_code,
            )
            if key in seen_lines[order_id]:
                continue
            seen_lines[order_id].add(key)
            qty = _dec(row.get("outbound_order_detail__expect_qty"))

            length = _dec_or_none(row.get("sku__length"))
            width = _dec_or_none(row.get("sku__width"))
            height = _dec_or_none(row.get("sku__height"))
            unit_weight = _dec_or_none(row.get("sku__weight"))
            volume = length * width * height * qty if all(
                v is not None for v in (length, width, height)
            ) else Decimal("0")
            weight = unit_weight * qty if unit_weight is not None else Decimal("0")
            orders[order_id].lines.append(
                OutboundOrderLine(
                    sku_id=int(sku_id),
                    sku_code=_text(row.get("sku__code")) or None,
                    sku_name=_text(row.get("sku__name")) or None,
                    category_id=row.get("sku__category_id"),
                    quantity=qty,
                    location_code=location_code,
                    location_source=location_source,
                    volume_cm3=volume,
                    weight_kg=weight,
                )
            )
        return list(orders.values())

    def analysis_movements(
        self, since: datetime | None = None, limit: int = 2000
    ) -> list[StockMovement]:
        rows = self._fetchall(
            "analysis_movements", {"since": since, "limit": limit}
        )
        enum_spec = self.config.enums.get("movement_type") or {}
        enum_field = str(enum_spec.get("field", ""))
        enum_values = {str(k): v for k, v in (enum_spec.get("values") or {}).items()}
        result: list[StockMovement] = []
        for row in rows:
            raw_type = row.get(f"inventory_history__{enum_field}") if enum_field else None
            result.append(
                StockMovement(
                    id=int(row["inventory_history__id"]),
                    sku_id=int(row["inventory_history__sku_id"]),
                    sku_code=_text(row.get("sku__code")) or None,
                    sku_name=_text(row.get("sku__name")) or None,
                    warehouse_id=row.get("inventory_history__warehouse_id"),
                    location_code=_text(row.get("inventory_history__location_code")) or None,
                    movement_type=enum_values.get(str(raw_type)) if raw_type is not None else None,
                    direction=row.get("inventory_history__direction"),
                    quantity=_dec(row.get("inventory_history__change_qty")),
                    biz_no=_text(row.get("inventory_history__biz_no")) or None,
                    occurred_at=_datetime_or_none(row.get("inventory_history__create_time")),
                )
            )
        return result

    def batch_available(self, sku_code: str) -> bool:
        rows = self._fetchall("batch_existence", {"sku_code": sku_code})
        return bool(rows and int(rows[0].get("batch_count") or 0) > 0)

    def stock_warnings(self) -> list[StockWarning]:
        rows = self._fetchall("list_stock_warnings", {})
        return [
            StockWarning(
                id=int(row["stock_warning__id"]),
                sku_id=int(row["stock_warning__sku_id"]),
                sku_code=_text(row.get("sku__code")) or None,
                sku_name=_text(row.get("sku__name")) or None,
                warehouse_id=row.get("stock_warning__warehouse_id"),
                warehouse_code=_text(row.get("warehouse__code")) or None,
                min_stock=_dec(row.get("stock_warning__min_stock")),
                max_stock=_dec_or_none(row.get("stock_warning__max_stock")),
                status=row.get("stock_warning__status"),
            )
            for row in rows
        ]

    def task_records(
        self, warehouse_code: str | None = None, limit: int = 1000
    ) -> list[TaskRecord]:
        rows = self._fetchall(
            "list_tasks", {"warehouse_code": warehouse_code, "limit": limit}
        )
        return [
            TaskRecord(
                id=int(row["task__id"]),
                task_no=_text(row.get("task__task_no")),
                warehouse_id=row.get("task__warehouse_id"),
                warehouse_code=_text(row.get("warehouse__code")) or None,
                order_id=row.get("task__order_id"),
                status=row.get("task__status"),
                abnormal_reason=_text(row.get("task__abnormal_reason")) or None,
                executor_name=_text(row.get("task__executor_name")) or None,
                finish_time=row.get("task__finish_time"),
                source_warehouse_id=row.get("task__source_warehouse_id"),
                target_warehouse_id=row.get("task__target_warehouse_id"),
                target_location_id=row.get("task__target_location_id"),
                target_row_no=row.get("task__target_row_no"),
                target_col_no=row.get("task__target_col_no"),
                target_layer_no=row.get("task__target_layer_no"),
                sort_order=row.get("task__sort_order"),
                created_at=row.get("task__create_time"),
            )
            for row in rows
        ]

    def device_records(self) -> list[Device]:
        rows = self._fetchall("list_devices", {})
        return [
            Device(
                id=int(row["device__id"]),
                code=_text(row.get("device__code")),
                name=_text(row.get("device__name")),
                device_type=row.get("device__device_type"),
                warehouse_id=row.get("device__warehouse_id"),
                warehouse_code=_text(row.get("warehouse__code")) or None,
                status=row.get("device__status"),
                maintain_cycle=row.get("device__maintain_cycle"),
                last_maintain_time=row.get("device__last_maintain_time"),
            )
            for row in rows
        ]

    def maintenance_records(self) -> list[MaintenanceRecord]:
        rows = self._fetchall("list_maintenance", {})
        return [
            MaintenanceRecord(
                id=int(row["maintenance_record__id"]),
                record_no=_text(row.get("maintenance_record__record_no")),
                device_id=int(row["maintenance_record__device_id"]),
                device_code=_text(row.get("device__code")) or None,
                maintenance_type=row.get("maintenance_record__maintenance_type"),
                title=_text(row.get("maintenance_record__title")) or None,
                report_time=row.get("maintenance_record__report_time"),
                start_time=row.get("maintenance_record__start_time"),
                end_time=row.get("maintenance_record__end_time"),
                labor_minutes=int(row.get("maintenance_record__labor_minutes") or 0),
                total_cost=_dec(row.get("maintenance_record__total_cost")),
                status=row.get("maintenance_record__status"),
            )
            for row in rows
        ]

    def check_results(self) -> list[CheckResult]:
        rows = self._fetchall("list_check_results", {})
        return [
            CheckResult(
                id=int(row["check_order_detail__id"]),
                order_no=_text(row.get("check_order__order_no")),
                warehouse_code=_text(row.get("warehouse__code")) or None,
                sku_id=int(row["check_order_detail__sku_id"]),
                sku_code=_text(row.get("sku__code")) or None,
                sku_name=_text(row.get("sku__name")) or None,
                location_code=_text(row.get("check_order_detail__location_code")) or None,
                book_qty=_dec(row.get("check_order_detail__book_qty")),
                real_qty=_dec_or_none(row.get("check_order_detail__real_qty")),
                item_count=int(row.get("check_order__item_count") or 0),
                input_count=int(row.get("check_order__input_count") or 0),
                status=row.get("check_order__status"),
                finish_time=row.get("check_order__finish_time"),
            )
            for row in rows
        ]

    def inbound_receipts(self) -> list[InboundReceipt]:
        rows = self._fetchall("list_inbound_receipts", {})
        return [
            InboundReceipt(
                id=int(row["inbound_order_detail__id"]),
                order_no=_text(row.get("inbound_order__order_no")),
                warehouse_code=_text(row.get("warehouse__code")) or None,
                order_status=(
                    int(row.get("inbound_order__status"))
                    if row.get("inbound_order__status") not in (None, "")
                    else None
                ),
                expect_time=_datetime_or_none(row.get("inbound_reserve__expect_time")),
                sku_id=int(row["inbound_order_detail__sku_id"]),
                sku_code=_text(row.get("sku__code")) or None,
                sku_name=_text(row.get("sku__name")) or None,
                expect_qty=_dec(row.get("inbound_order_detail__expect_qty")),
                recv_qty=_dec(row.get("inbound_order_detail__recv_qty")),
            )
            for row in rows
        ]

    def fulfillment_orders(
        self, warehouse_code: str | None = None
    ) -> list[FulfillmentOrder]:
        rows = self._fetchall(
            "list_fulfillment_orders", {"warehouse_code": warehouse_code}
        )
        result: dict[int, FulfillmentOrder] = {}
        for row in rows:
            order_id = int(row["outbound_order__id"])
            if order_id not in result:
                result[order_id] = FulfillmentOrder(
                    id=order_id,
                    order_no=_text(row.get("outbound_order__order_no")),
                    warehouse_code=_text(row.get("warehouse__code")) or None,
                    status=row.get("outbound_order__status"),
                    priority=row.get("outbound_order__priority"),
                    plan_time=row.get("outbound_order__plan_time"),
                    ship_time=row.get("outbound_order__ship_time"),
                    carrier_code=_text(row.get("outbound_order__carrier_code")) or None,
                    created_at=row.get("outbound_order__create_time"),
                    task_status=row.get("task__status"),
                    task_finish_time=row.get("task__finish_time"),
                    abnormal_reason=_text(row.get("task__abnormal_reason")) or None,
                )
        return list(result.values())

    def health_check(self) -> bool:
        kwargs = _connection_kwargs(self.connection_kwargs)
        pool = pool_for(kwargs)
        connection = pool.acquire() if pool is not None else pymysql.connect(**kwargs)
        try:
            _assert_readonly_grants(connection)
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 AS ok")
                return bool(cursor.fetchone())
        finally:
            if pool is not None:
                pool.release(connection)
            else:
                connection.close()
