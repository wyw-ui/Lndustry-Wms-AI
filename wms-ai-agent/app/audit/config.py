from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

from ..config import BASE_DIR

API_CONTRACT_PATH = BASE_DIR / "config" / "api-contract.json"


@lru_cache(maxsize=1)
def load_api_contract() -> dict[str, Any]:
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
        "required_role": str(endpoint.get("requiredRole") or ""),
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


class StartupConfigError(ValueError):
    """必须在服务启动阶段终止的硬性配置错误，不能被降级分支吞掉。"""


@dataclass(frozen=True)
class ExecutionConfig:
    mode: str
    raw: dict[str, Any]

    @classmethod
    def from_yaml(cls, path: Path, mode_override: str | None = None) -> "ExecutionConfig":
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        
        data = resolve_contract_refs(data)
        mode = str(mode_override or data.get("mode") or "audit_only")
        if mode not in {"audit_only", "api", "sql", "dry_run"}:
            raise ValueError(f"未知执行模式: {mode}")
        return cls(mode=mode, raw=data)

    def validate_startup(self) -> None:
        """api 模式启动校验：必须配置服务账号令牌，避免运行时静默跳过写库。

        现场单账号口径（经客户确认）：WMS_API_TOKEN 是唯一权限主体，审批人姓名
        只作操作留痕。dry_run / audit_only / sql 不受影响。
        """
        if self.mode != "api":
            return
        api = self.raw.get("api") or {}
        if not bool(api.get("require_token", False)):
            raise StartupConfigError(
                "启动校验失败：api 模式要求 api.require_token=true。"
            )
        if not (os.environ.get("WMS_API_TOKEN") or "").strip():
            raise StartupConfigError(
                "启动校验失败：api 模式要求 api.require_token=true，"
                "但环境变量 WMS_API_TOKEN 为空。"
                "请配置令牌后重启，或改用 audit_only/dry_run 模式。"
            )
        # 第 49 轮 fail-closed：未配置 postcheck 读回端点的写映射禁止 api 模式启动，
        # 不允许「写请求返回 200」被当成业务结果已验证（postcheck=unverified 仍算成功）。
        if bool(api.get("execution_requires_postcheck", True)):
            global_pc = api.get("postcheck") or {}
            has_global = isinstance(global_pc, Mapping) and bool(
                global_pc.get("path") or global_pc.get("contract_ref")
            )
            missing: list[str] = []
            for stype, spec in (api.get("endpoints") or {}).items():
                if stype == "default" or not isinstance(spec, Mapping):
                    continue
                pc = spec.get("postcheck") or global_pc
                if not (isinstance(pc, Mapping) and (pc.get("path") or pc.get("contract_ref"))):
                    missing.append(stype)
            if missing:
                raise StartupConfigError(
                    "启动校验失败：api 模式要求每个写映射配置 postcheck 读回端点，"
                    f"缺失：{sorted(missing)}；未配置 postcheck 禁止宣称执行成功（fail-closed）"
                )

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
        api = self.raw.get("api") or {}
        endpoints = api.get("endpoints") or {}
        default = endpoints.get("default") or {}
        default_cfg = dict(default) if isinstance(default, dict) else {}
        value = endpoints.get(suggestion_type) or default or "/"
        config = dict(value) if isinstance(value, dict) else {"path": str(value)}
        # 具体映射未覆写的口径（如 precheck）继承 default，保证全部 12 个映射都有只读前置校验。
        for key, item in default_cfg.items():
            config.setdefault(key, item)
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
        endpoint = self.api_endpoint_config(suggestion_type)
        precheck = endpoint.get("precheck")
        if not isinstance(precheck, dict):
            return {}
        return dict(precheck)

    def api_snapshot_config(self, suggestion_type: str) -> dict[str, Any]:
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

    def api_idempotency_config(self, suggestion_type: str) -> dict[str, Any]:
        """契约 1.0.6：返回该建议类型适用的幂等配置。

        仅当端点 contract_ref 命中 apply_contract_refs 时启用，避免把
        refreshTotal 等非幂等端点误纳入读回/header 承诺。
        """
        api = self.raw.get("api") or {}
        item = api.get("idempotency")
        if not isinstance(item, dict):
            return {}
        refs = item.get("apply_contract_refs") or []
        endpoint = self.api_endpoint_config(suggestion_type)
        if not bool(item.get("enabled", False)):
            return {}
        if refs and endpoint.get("contract_ref") not in refs:
            return {}
        return dict(item)

    @property
    def snapshot_enabled(self) -> bool:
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
