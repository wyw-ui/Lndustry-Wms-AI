"""审计库结构与执行器配置加载。

具体库名/表名/列名只来自 config/*.yaml，本模块只暴露逻辑字段名。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from ..config import BASE_DIR

API_CONTRACT_PATH = BASE_DIR / "config" / "api-contract.json"


@lru_cache(maxsize=1)
def load_api_contract() -> dict[str, Any]:
    """加载统一接口契约（机器可读唯一真源）。"""
    return json.loads(API_CONTRACT_PATH.read_text(encoding="utf-8"))


def _contract_endpoint(ref: str) -> dict[str, Any]:
    contract = load_api_contract()
    services = contract.get("services") or {}
    for service_name in ("wms", "ai"):
        endpoint = ((services.get(service_name) or {}).get("endpoints") or {}).get(ref)
        if isinstance(endpoint, dict):
            return endpoint
    raise ValueError(f"接口契约 {API_CONTRACT_PATH.name} 未定义端点: {ref}")


def resolve_contract_refs(value: Any) -> Any:
    """递归把 {"contract_ref": "key", ...overrides} 替换为契约端点配置。

    contract_ref 只提供 path/method/auth/risk；业务参数（query_params、
    body_template、precheck.guard、snapshot 口径）仍留在 execution.yaml，
    由本函数合并，保证「路径只改一个文件」而业务策略仍就近可读。
    """
    if isinstance(value, list):
        return [resolve_contract_refs(item) for item in value]
    if not isinstance(value, dict):
        return value
    ref = value.get("contract_ref")
    if not ref:
        return {key: resolve_contract_refs(item) for key, item in value.items()}
    endpoint = _contract_endpoint(str(ref))
    resolved: dict[str, Any] = {
        "contract_ref": str(ref),
        "path": str(endpoint.get("path") or ""),
        "http_method": str(endpoint.get("method") or "POST"),
        "auth": str(endpoint.get("auth") or "none"),
        "risk": str(endpoint.get("risk") or "read"),
        # precheck 使用 url 字段；与 path 同源，避免同一接口写两遍。
        "url": str(endpoint.get("path") or ""),
    }
    for key, item in value.items():
        if key == "contract_ref":
            continue
        resolved[key] = resolve_contract_refs(item)
    return resolved


@dataclass(frozen=True)
class AuditSchema:
    database: str
    tables: dict[str, str]
    columns: dict[str, dict[str, str]]
    ddl: dict[str, str]
    statuses: tuple[str, ...]

    @classmethod
    def from_yaml(cls, path: Path) -> "AuditSchema":
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return cls(
            database=str(data["database"]),
            tables={str(k): str(v) for k, v in (data.get("tables") or {}).items()},
            columns={
                str(entity): {str(k): str(v) for k, v in (fields or {}).items()}
                for entity, fields in (data.get("columns") or {}).items()
            },
            ddl={str(k): str(v) for k, v in (data.get("ddl") or {}).items()},
            statuses=tuple(str(item) for item in (data.get("statuses") or [])),
        )

    def table(self, logical: str) -> str:
        try:
            return self.tables[logical]
        except KeyError as exc:
            raise ValueError(f"审计配置未定义逻辑表: {logical}") from exc

    def column(self, logical_table: str, logical_field: str) -> str:
        try:
            return self.columns[logical_table][logical_field]
        except KeyError as exc:
            raise ValueError(
                f"审计配置未定义字段: {logical_table}.{logical_field}"
            ) from exc

    def columns_map(self, logical_table: str) -> dict[str, str]:
        try:
            return dict(self.columns[logical_table])
        except KeyError as exc:
            raise ValueError(f"审计配置未定义逻辑表: {logical_table}") from exc


@dataclass(frozen=True)
class ExecutionConfig:
    mode: str
    raw: dict[str, Any]

    @classmethod
    def from_yaml(cls, path: Path, mode_override: str | None = None) -> "ExecutionConfig":
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        # 统一契约：endpoint 路径只出现在 api-contract.json，执行配置用 contract_ref 引用。
        data = resolve_contract_refs(data)
        mode = str(mode_override or data.get("mode") or "audit_only")
        if mode not in {"audit_only", "api", "sql", "dry_run"}:
            raise ValueError(f"未知执行模式: {mode}")
        return cls(mode=mode, raw=data)

    @property
    def audit_only_message(self) -> str:
        return str(
            (self.raw.get("audit_only") or {}).get("result_message")
            or "审计闭环完成，未对业务库写入"
        )

    def api_endpoint(self, suggestion_type: str) -> str:
        api = self.raw.get("api") or {}
        endpoints = api.get("endpoints") or {}
        value = endpoints.get(suggestion_type) or endpoints.get("default") or "/"
        if isinstance(value, dict):
            return str(value.get("path") or value.get("endpoint") or "/")
        return str(value)

    def api_endpoint_config(self, suggestion_type: str) -> dict[str, Any]:
        """返回按 suggestion_type 区分的完整 endpoint 配置。

        兼容旧的字符串写法；新写法可在 endpoints 的 dict 项中给出
        http_method / query_params / body_template / precheck / snapshot_tables。
        也兼容 endpoint_policies：把策略与字符串 endpoint 分开放置，避免破坏
        按 endpoints 字符串注册路由的兼容口径。
        """
        api = self.raw.get("api") or {}
        endpoints = api.get("endpoints") or {}
        value = endpoints.get(suggestion_type) or endpoints.get("default") or "/"
        config = dict(value) if isinstance(value, dict) else {"path": str(value)}
        policies = api.get("endpoint_policies") or {}
        policy = policies.get(suggestion_type) if isinstance(policies, dict) else None
        if isinstance(policy, dict):
            merged = dict(policy)
            merged.update(config)
            return merged
        return config

    @property
    def api_base_url(self) -> str:
        return str((self.raw.get("api") or {}).get("base_url") or "").rstrip("/")

    @property
    def api_timeout(self) -> float:
        return float((self.raw.get("api") or {}).get("timeout_seconds") or 3)

    def api_precheck(self, suggestion_type: str) -> dict[str, Any]:
        """读取该 suggestion_type 的操作前只读校验配置；未配置返回空字典。

        兼容旧的字符串 endpoint 写法。url / guard / fail_message 全部来自 YAML，
        Python 不内置任何业务断言。
        """
        endpoint = self.api_endpoint_config(suggestion_type)
        precheck = endpoint.get("precheck")
        if not isinstance(precheck, dict):
            return {}
        return dict(precheck)

    def api_snapshot_config(self, suggestion_type: str) -> dict[str, Any]:
        """读取 api 模式快照口径：逻辑表别名列表 + 参数化 where 模板。"""
        endpoint = self.api_endpoint_config(suggestion_type)
        tables = endpoint.get("snapshot_tables") or []
        where = endpoint.get("snapshot_where") or {}
        if not isinstance(tables, list) or not isinstance(where, dict):
            raise ValueError(
                f"{suggestion_type} 的 snapshot_tables/snapshot_where 配置格式非法"
            )
        return {
            "tables": [str(item) for item in tables],
            "where": {str(key): value for key, value in where.items()},
        }

    @property
    def snapshot_enabled(self) -> bool:
        """仅 api/sql 模式产生快照；audit_only 与 dry_run 不写快照。"""
        return self.mode in {"api", "sql"}


@lru_cache(maxsize=1)
def load_audit_schema() -> AuditSchema:
    return AuditSchema.from_yaml(BASE_DIR / "config" / "audit_schema.yaml")


@lru_cache(maxsize=2)
def load_execution_config(mode_override: str | None = None) -> ExecutionConfig:
    return ExecutionConfig.from_yaml(
        BASE_DIR / "config" / "execution.yaml",
        mode_override=mode_override or os.environ.get("EXECUTION_MODE"),
    )
