"""P3-6：启动时 18 份配置交叉一致性校验（fail-fast）。

校验真源关系：
  entity_catalog.yaml 实体↔表 ↔ adapters/*.yaml 表名
  form_definitions.yaml 表单 ↔ entity_catalog / api-contract.json
  staleness_rules.yaml 规则实体/状态 ↔ entity_catalog / status_labels
  intent_examples.yaml 护栏工具 ↔ 工具注册表
  llm_eval_matrix.yaml 对抗守卫 ↔ 守卫注册表
  algorithm_params.yaml 内部自洽（复用 validate_algorithm_config）

默认严格模式：发现 error 时启动失败（WMS_CONFIG_STRICT=false 可降级为告警，
仅用于离线排障，禁止生产使用）。不修改任何配置文件。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Iterable

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

BASE_DIR = Path(__file__).resolve().parent.parent / "config"


def _load_yaml(path: Path) -> dict[str, Any]:
    if yaml is None or not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"配置文件解析失败 {path.name}: {exc}") from exc


def validate_startup_configs(
    adapter_tables: Iterable[str] | None = None,
    tool_names: Iterable[str] | None = None,
    guard_names: Iterable[str] | None = None,
    config_dir: Path | None = None,
) -> dict[str, Any]:
    """返回 {ok, errors, warnings, checked_files}。"""
    root = config_dir or BASE_DIR
    errors: list[str] = []
    warnings: list[str] = []
    checked: list[str] = []
    names = [
        "action_definitions.yaml", "algorithm_backtest.yaml", "algorithm_params.yaml",
        "audit_schema.yaml", "calibration.yaml", "calibration_values.yaml",
        "display_values.yaml", "entity_catalog.yaml",
        "execution.api_realtime.yaml", "execution.test_api.yaml", "execution.test_sql.yaml",
        "execution.yaml", "field_labels.yaml", "form_definitions.yaml",
        "intent_examples.yaml", "list_query_aliases.yaml", "llm_eval_matrix.yaml",
        "model_regression_matrix.yaml", "ocr_fields.yaml", "staleness_rules.yaml",
        "api-contract.json",
    ]
    data: dict[str, Any] = {}
    for name in names:
        path = root / name
        if not path.exists():
            errors.append(f"缺少必需配置文件: {name}")
            continue
        checked.append(name)
        if name.endswith(".json"):
            try:
                data[name] = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name} 解析失败: {exc}")
        else:
            data[name] = _load_yaml(path)

    catalog = data.get("entity_catalog.yaml", {}).get("entities") or {}
    forms = data.get("form_definitions.yaml", {}).get("forms") or {}
    staleness = data.get("staleness_rules.yaml", {}) or {}
    intent = data.get("intent_examples.yaml", {}) or {}
    contract = data.get("api-contract.json", {}) or {}
    wms_endpoints = (
        ((contract.get("services") or {}).get("wms") or {}).get("endpoints") or {}
    )
    adapter_table_map = dict(adapter_tables or {})
    adapter_table_set = set(adapter_table_map)
    tool_set = set(tool_names or ())
    guard_set = set(guard_names or ())

    # 1) 实体目录 ↔ 适配器逻辑实体/物理表名
    # 适配器 tables 是「逻辑实体 → 物理表名」映射；不同 WMS 物理表名不同（如 t_order），
    # 因此校验逻辑实体是否齐全，物理表名差异仅提示，不误判为配置错误。
    # 只有「过期巡检规则实际要查业务表」的实体才要求必须存在于当前适配器；
    # entity_catalog 是覆盖全表单的超集，轻量适配器不含全部表时降级为警告。
    rules = staleness.get("rules") or {}
    active_entities = {
        str(spec.get("entity") or "")
        for spec in rules.values()
        if isinstance(spec, dict)
    }
    if adapter_table_set:
        for entity, spec in catalog.items():
            if not isinstance(spec, dict):
                continue
            table = str(spec.get("table") or "")
            if entity in adapter_table_set and table:
                actual = str(adapter_table_map.get(entity) or "")
                if actual and actual != table:
                    warnings.append(
                        f"entity_catalog.entities.{entity}.table={table} 与当前适配器物理表 {actual} 不同"
                        "（多 WMS 适配允许，仅供核对）"
                    )
            elif entity not in adapter_table_set:
                message = f"entity_catalog.entities.{entity} 未在当前适配器的 tables 映射中"
                if entity in active_entities:
                    errors.append(message + "（过期巡检规则需要查询该业务实体）")
                else:
                    warnings.append(message + "（非巡检实体，轻量适配器可不含该表）")
    # 2) 表单 ↔ 实体目录 / API 契约
    for form_name, spec in forms.items():
        if not isinstance(spec, dict):
            continue
        entity = str(spec.get("entity") or "")
        if entity and catalog and entity not in catalog:
            errors.append(f"form_definitions.forms.{form_name}.entity={entity} 未在 entity_catalog 定义")
        wms_api = spec.get("wms_api") or {}
        ref = str(wms_api.get("contract_ref") or "") if isinstance(wms_api, dict) else ""
        if ref and wms_endpoints and ref not in wms_endpoints:
            errors.append(f"form_definitions.forms.{form_name}.wms_api.contract_ref={ref} 未在 api-contract.json 声明")
    # 3) 过期规则 ↔ 实体目录 / 状态字典
    status_labels = staleness.get("status_labels") or {}
    for rule_name, spec in rules.items():
        if not isinstance(spec, dict):
            continue
        entity = str(spec.get("entity") or "")
        if entity and catalog and entity not in catalog:
            errors.append(f"staleness_rules.rules.{rule_name}.entity={entity} 未在 entity_catalog 定义")
        allowed = spec.get("allowed_status") or []
        labels = status_labels.get(entity) or {}
        if isinstance(labels, dict) and allowed:
            unknown = [str(s) for s in allowed if str(s) not in {str(k) for k in labels}]
            if unknown:
                errors.append(
                    f"staleness_rules.rules.{rule_name}.allowed_status={unknown} "
                    f"不在 status_labels.{entity} 中"
                )
    # 4) 意图护栏 ↔ 工具注册表
    if tool_set:
        for guard in intent.get("routing_guardrails") or []:
            if isinstance(guard, dict):
                target = str(guard.get("tool") or "")
                if target and target not in tool_set:
                    errors.append(f"intent_examples.routing_guardrails[{target}] 不在已注册工具清单中")
        for tool_name in (intent.get("tools") or {}):
            if tool_name not in tool_set:
                warnings.append(f"intent_examples.tools.{tool_name} 不在已注册工具清单中（不影响启动）")
    # 5) 对抗集守卫 ↔ 守卫注册表（含第 41 轮 E-2 注入双向集）
    if guard_set:
        for section in ("adversarial_cases", "injection_cases"):
            for case in (data.get("llm_eval_matrix.yaml", {}).get(section) or []):
                if not isinstance(case, dict):
                    continue
                default_guard = "suspects_injection" if section == "injection_cases" else ""
                guard = str(case.get("guard") or default_guard)
                if guard and guard not in guard_set:
                    errors.append(f"llm_eval_matrix.{section}[{case.get('name')}].guard={guard} 未注册")
    # 6) 算法参数内部自洽
    from .algorithms.params import validate_algorithm_config
    for warning in validate_algorithm_config(data.get("algorithm_params.yaml") or {}):
        warnings.append(f"algorithm_params: {warning}")
    # 7) 现场标定值合法性（防止落库越界值污染仿真/库位决策）
    from .calibration import validate_calibration_update
    calibration_values = data.get("calibration_values.yaml", {}).get("values") or {}
    if calibration_values:
        try:
            validate_calibration_update(calibration_values)
        except ValueError as exc:
            errors.append(f"calibration_values.yaml: {exc}")
    # 8) P1-8 执行器端点黑名单/白名单分类门禁（与 scripts/check_executor_endpoints.py 同源）
    from .audit.executor import check_endpoint_classification
    errors.extend(check_endpoint_classification(root))

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "checked_files": checked,
        "checked_count": len(checked),
    }


def enforce_startup_configs(**kwargs: Any) -> dict[str, Any]:
    """启动门禁：默认 fail-fast；显式 WMS_CONFIG_STRICT=false 时降级为告警。"""
    result = validate_startup_configs(**kwargs)
    strict = os.environ.get("WMS_CONFIG_STRICT", "true").strip().lower() not in {"0", "false", "no", "off"}
    if result["errors"]:
        message = "启动配置一致性校验失败：\n- " + "\n- ".join(result["errors"])
        if strict:
            raise RuntimeError(message)
    return result
