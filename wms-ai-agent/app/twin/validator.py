"""在线建议数字孪生只读验证关卡（路径二）。

- 独立于 LLM 核心：用 SimPy 真实快照与物理规则验证建议的可行性，prompt 注入无法改变其判断。
- 只读：不写审计库、不创建建议、不调用执行工具、不扩大单账号权限、不改 release_allowed。
- 语义边界：仅在取得确定性物理不可行证据时 status=BLOCKED；证据不足或快照新鲜度不可证明时
  返回 UNAVAILABLE 并显式披露，绝不伪称「已验证通过」。BLOCKED 阻止进入建议中心；
  UNAVAILABLE 不自动放行进入可执行状态，只能由人工在知情后审批兜底。
- 快照新鲜度：PASS/BLOCKED 必须基于可证明新鲜的快照；超过最大可接受延迟或缺少采集时间戳
  一律降级 UNAVAILABLE，防止用过期快照绕过物理下界校验。
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from ..simulation.engine import run_simulation as _default_sim_runner

_DEFAULT_MAX_SNAPSHOT_AGE_SECONDS = 300.0
_DISCLOSURE = (
    "TwinValidator 只读验证：BLOCKED 表示确定性物理不可行（禁止进入建议中心）；"
    "UNAVAILABLE 表示快照/模型/字段不足或新鲜度不可证明，未验证通过，禁止自动放行，"
    "须人工在知情后审批兜底；PASS 仅表示在新鲜快照下通过物理下界校验，"
    "本验证不替代人工审批，也不改变发布门禁。"
)
_SEVERITY = {
    "BLOCKED": "CRITICAL_BLOCKED",
    "UNAVAILABLE": "WARNING_UNVERIFIED",
    "PASS": "INFO_VERIFIED",
}


def _max_snapshot_age_seconds() -> float:
    """最大可接受快照延迟（秒）；非法配置保守回退默认 300s，禁止 0/负值关闭新鲜度门禁。"""
    try:
        raw = float(os.environ.get("WMS_TWIN_MAX_SNAPSHOT_AGE_SECONDS", "300"))
    except (TypeError, ValueError):
        return _DEFAULT_MAX_SNAPSHOT_AGE_SECONDS
    return raw if raw > 0 else _DEFAULT_MAX_SNAPSHOT_AGE_SECONDS


def _outcome(
    status: str,
    engine: str,
    reasons: list[str],
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "status": status,
        "severity": _SEVERITY.get(status, "WARNING_UNVERIFIED"),
        "blocking": status == "BLOCKED",
        "verified": status == "PASS",
        "engine": engine,
        "reasons": reasons,
        "evidence": evidence or {},
        "auto_execution_allowed": False,
        "human_approval_required": True,
        "unavailable_policy": "disclose_and_require_human_approval",
        "disclosure": _DISCLOSURE,
    }


def _load_snapshot(adapter: Any, warehouse_code: str) -> dict[str, Any]:
    """从真实适配器只读读取仿真快照；任何查询失败原样上抛，由调用方披露 UNAVAILABLE。"""
    return {
        "orders": adapter.pending_outbound_orders(
            warehouse_code=warehouse_code or None, limit=200
        ),
        "locations": adapter.list_locations(
            warehouse_code=warehouse_code or None, limit=500
        ),
        "devices": adapter.device_records(),
        "captured_at": time.time(),
        "snapshot_source": "live_read",
    }


def _snapshot_freshness(
    snapshot: Mapping[str, Any], *, max_age_seconds: float
) -> tuple[dict[str, Any], str | None]:
    """证明快照新鲜度；无时间戳、不可解析或超龄均 fail-closed 为 UNAVAILABLE。"""
    unknown = {
        "snapshot_freshness": "unverified",
        "snapshot_age_seconds": None,
        "snapshot_captured_at": None,
        "max_snapshot_age_seconds": max_age_seconds,
        "snapshot_source": snapshot.get("snapshot_source"),
    }
    raw = snapshot.get("captured_at")
    if raw is None:
        raw = snapshot.get("snapshot_timestamp")
    if raw is None or isinstance(raw, bool):
        return unknown, "TWIN_SNAPSHOT_AGE_UNVERIFIED: 快照缺少采集时间戳，无法证明新鲜度"
    try:
        if isinstance(raw, (int, float)):
            epoch = float(raw)
            captured = datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()
        elif isinstance(raw, str):
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            epoch = parsed.timestamp()
            captured = parsed.isoformat()
        else:
            raise ValueError("unsupported timestamp type")
    except (ValueError, OverflowError, OSError):
        return unknown, "TWIN_SNAPSHOT_AGE_UNVERIFIED: 快照采集时间戳不可解析"
    clock = time.time()
    if epoch > clock + 5.0:
        return unknown, "TWIN_SNAPSHOT_FUTURE_TIMESTAMP: 快照采集时间在未来，无法证明新鲜度"
    age = max(0.0, clock - epoch)
    evidence = {
        "snapshot_freshness": "fresh" if age <= max_age_seconds else "stale",
        "snapshot_age_seconds": round(age, 3),
        "snapshot_captured_at": captured,
        "max_snapshot_age_seconds": max_age_seconds,
        "snapshot_source": snapshot.get("snapshot_source") or "caller_supplied",
    }
    if age > max_age_seconds:
        return evidence, (
            f"TWIN_SNAPSHOT_STALE: 快照年龄 {age:.1f}s 超过最大可接受延迟 "
            f"{max_age_seconds:g}s，禁止据此判定 PASS/BLOCKED"
        )
    return evidence, None


def _declared_completion_minutes(content: Mapping[str, Any]) -> list[tuple[str, float]]:
    """提取建议中声明的完工时间；只接受可解析的真实数值，禁止把缺失当作 0。"""
    declared: list[tuple[str, float]] = []
    for key in ("wave_completion_minutes", "estimated_completion_minutes", "estimated_wave_minutes"):
        raw = content.get(key)
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            declared.append((key, float(raw)))
    rows = content.get("data")
    if isinstance(rows, list):
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            for key in ("estimated_wave_minutes", "estimated_completion_minutes"):
                raw = row.get(key)
                if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                    declared.append((f"data[{index}].{key}", float(raw)))
    return declared


def _physical_diagnostics_blocked(content: Mapping[str, Any]) -> list[str]:
    """沿用逐字段物理标定结论：blocking 或未白名单波次仍为确定性阻断。"""
    blocked: list[str] = []
    rows = content.get("data")
    if isinstance(rows, list):
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            diag = row.get("physical_diagnostics")
            if isinstance(diag, dict) and (
                diag.get("blocking") is True or diag.get("suggestion_center_whitelisted") is False
            ):
                blocked.append(
                    f"PHYSICAL_DIAGNOSTICS_BLOCKING: 波次 {row.get('wave_index', index + 1)} "
                    "物理诊断阻断或未白名单"
                )
    return blocked


def _validate_wave(
    content: Mapping[str, Any],
    *,
    adapter: Any,
    snapshot: Mapping[str, Any] | None,
    warehouse_code: str,
    sim_runner: Callable[..., dict[str, Any]],
    max_snapshot_age_seconds: float,
    reasons: list[str],
) -> dict[str, Any]:
    """用 SimPy 真实快照做在线物理下界校验；快照不可得或不新鲜即 UNAVAILABLE。"""
    try:
        snap = dict(snapshot) if snapshot is not None else _load_snapshot(adapter, warehouse_code)
    except Exception as exc:  # noqa: BLE001 - 只读快照不可得必须披露，禁止伪造
        reasons.append(f"TWIN_SNAPSHOT_UNAVAILABLE: 真实快照读取失败（{type(exc).__name__}）")
        return _outcome("UNAVAILABLE", "none", reasons, {"snapshot_basis": "live_snapshot"})

    freshness, freshness_error = _snapshot_freshness(
        snap, max_age_seconds=max_snapshot_age_seconds
    )
    base_evidence = {"snapshot_basis": "live_snapshot", **freshness}
    if freshness_error:
        reasons.append(freshness_error)
        return _outcome("UNAVAILABLE", "none", reasons, base_evidence)

    if not snap.get("orders") or not snap.get("devices") or not snap.get("locations"):
        reasons.append("TWIN_SNAPSHOT_UNAVAILABLE: 真实订单/设备/库位快照不完整，SimPy 不造数")
        return _outcome("UNAVAILABLE", "none", reasons, base_evidence)

    try:
        sim = sim_runner(
            orders=snap["orders"],
            locations=snap["locations"],
            devices=snap["devices"],
            warehouse_code=warehouse_code,
        )
    except Exception as exc:  # noqa: BLE001 - 模型不可执行不得伪装成 PASS
        reasons.append(f"TWIN_SIMPY_UNAVAILABLE: SimPy 推演失败（{type(exc).__name__}）")
        return _outcome("UNAVAILABLE", "none", reasons, base_evidence)

    source = sim.get("data_source") or {}
    metrics = sim.get("metrics") or {}
    if any(source.get(key) != "real_snapshot" for key in ("orders", "locations", "devices")):
        reasons.append("TWIN_SIMPY_UNAVAILABLE: 仿真未确认全量真实快照来源")
        return _outcome("UNAVAILABLE", "none", reasons, base_evidence)
    if int(metrics.get("skipped_orders") or 0) > 0:
        reasons.append("TWIN_SIMPY_INCOMPLETE_SNAPSHOT: 存在无法映射库位而跳过的订单，物理下界不可信")
        return _outcome("UNAVAILABLE", "none", reasons, base_evidence)
    if metrics.get("durations_reliable") is False:
        reasons.append(
            "TWIN_SIMPY_UNRELIABLE_DURATIONS: 存在无真实拣货库位的波次，"
            "makespan 含未验证耗时，不得作为物理下界"
        )
        return _outcome("UNAVAILABLE", "none", reasons, base_evidence)

    makespan = float(metrics.get("makespan_minutes") or 0)
    evidence = {
        **base_evidence,
        "engine": "simpy",
        "makespan_minutes": makespan,
        "task_count": metrics.get("task_count"),
        "device_capacity": metrics.get("device_capacity"),
        "skipped_orders": metrics.get("skipped_orders"),
        "time_basis": metrics.get("time_basis"),
        "warnings": sim.get("warnings") or [],
    }
    if makespan <= 0:
        reasons.append("TWIN_SIMPY_UNAVAILABLE: SimPy 未产出有效物理完工时间")
        return _outcome("UNAVAILABLE", "none", reasons, evidence)

    below_floor = [
        (field, value) for field, value in _declared_completion_minutes(content)
        if value + 1e-6 < makespan
    ]
    if below_floor:
        details = ", ".join(f"{field}={value} < simpy_makespan={makespan}" for field, value in below_floor)
        reasons.append(f"TWIN_SIMPY_COMPLETION_BELOW_PHYSICAL_FLOOR: {details}（单位：分钟）")
        return _outcome("BLOCKED", "simpy", reasons, evidence)
    return _outcome("PASS", "simpy", reasons, evidence)


def _validate_location(content: Mapping[str, Any], reasons: list[str]) -> dict[str, Any]:
    """库位/移库建议：3D 层间提升可行性（任一行缺字段即整批 UNAVAILABLE，不伪称通过）。"""
    rows = content.get("data")
    items = rows if isinstance(rows, list) and rows else [content]
    checked = 0
    skipped = 0
    for item in items:
        if not isinstance(item, dict):
            skipped += 1
            continue
        from_layer = item.get("from_layer_no", item.get("from_layer"))
        to_layer = item.get("to_layer_no", item.get("to_layer"))
        lift = item.get("lift_available")
        if from_layer is None or to_layer is None or lift is None:
            skipped += 1
            continue
        checked += 1
        if str(from_layer) != str(to_layer) and not bool(lift):
            reasons.append(
                f"TWIN_CROSS_LAYER_LIFT_UNAVAILABLE: 跨层 {from_layer}->{to_layer} 但提升设备不可用"
            )
            return _outcome(
                "BLOCKED", "physical_rules", reasons,
                {"checked_locations": checked, "skipped_locations": skipped,
                 "total_locations": len(items), "snapshot_basis": "suggestion_fields_only"},
            )
    evidence = {
        "checked_locations": checked,
        "skipped_locations": skipped,
        "total_locations": len(items),
        "snapshot_basis": "suggestion_fields_only",
    }
    if skipped:
        reasons.append(
            f"TWIN_LOCATION_UNAVAILABLE: {skipped}/{len(items)} 条库位建议缺少 "
            "from_layer/to_layer/lift_available 真实字段，整批未验证通过"
        )
        return _outcome("UNAVAILABLE", "none", reasons, evidence)
    if not checked:
        reasons.append("TWIN_LOCATION_UNAVAILABLE: 缺少 from_layer/to_layer/lift_available 真实字段")
        return _outcome("UNAVAILABLE", "none", reasons, evidence)
    return _outcome("PASS", "physical_rules", reasons, evidence)


def _validate_replenishment(content: Mapping[str, Any], reasons: list[str]) -> dict[str, Any]:
    """补货建议：提前期库存轨迹，按此补货若在提前期内缺货则确定性阻断。

    字段口径与真实建议中心一致：既支持顶层字段，也支持 data 列表逐行字段。
    任一行缺字段即整批 UNAVAILABLE，禁止「1 条通过就给整批 PASS」的以偏概全。
    """
    rows = content.get("data")
    items = rows if isinstance(rows, list) and rows else [content]
    candidates = [row for row in items if isinstance(row, Mapping)]
    checked = 0
    skipped = len(items) - len(candidates)
    for item in candidates:
        on_hand = item.get("on_hand")
        qty = item.get("suggested_qty", item.get("replenish_qty"))
        demand = item.get("projected_demand_during_lead_time")
        values = [on_hand, qty, demand]
        if any(not isinstance(v, (int, float)) or isinstance(v, bool) for v in values):
            skipped += 1
            continue
        checked += 1
        supply = float(on_hand) + float(qty)
        need = float(demand)
        evidence = {
            "on_hand": on_hand,
            "suggested_qty": qty,
            "projected_demand_during_lead_time": demand,
            "snapshot_basis": "suggestion_fields_only",
            "checked_items": checked,
            "skipped_items": skipped,
            "total_items": len(items),
        }
        if supply + 1e-6 < need:
            reasons.append(
                f"TWIN_REPLENISHMENT_LEADTIME_SHORTAGE: 提前期可用 {supply} < 预计需求 {need}"
            )
            return _outcome("BLOCKED", "physical_rules", reasons, evidence)
    evidence = {
        "snapshot_basis": "suggestion_fields_only",
        "checked_items": checked,
        "skipped_items": skipped,
        "total_items": len(items),
    }
    if skipped:
        reasons.append(
            f"TWIN_REPLENISHMENT_UNAVAILABLE: {skipped}/{len(items)} 条补货建议缺少 "
            "on_hand / suggested_qty / projected_demand_during_lead_time 真实数值，整批未验证通过"
        )
        return _outcome("UNAVAILABLE", "none", reasons, evidence)
    if not checked:
        reasons.append(
            "TWIN_REPLENISHMENT_UNAVAILABLE: 缺少 on_hand / suggested_qty / "
            "projected_demand_during_lead_time 真实数值"
        )
        return _outcome("UNAVAILABLE", "none", reasons, evidence)
    return _outcome("PASS", "physical_rules", reasons, evidence)


def validate_suggestion_pre_approval(
    content: Mapping[str, Any],
    *,
    suggestion_type: str = "",
    adapter: Any = None,
    warehouse_code: str = "",
    snapshot: Mapping[str, Any] | None = None,
    sim_runner: Callable[..., dict[str, Any]] | None = None,
    max_snapshot_age_seconds: float | None = None,
    field_only: bool = False,
) -> dict[str, Any]:
    """建议进入审批/建议中心前的只读物理验证；任何阻断原因均为确定性证据。"""
    body = content if isinstance(content, Mapping) else {}
    stype = str(suggestion_type or "").lower()
    reasons = _physical_diagnostics_blocked(body)
    if reasons:
        return _outcome(
            "BLOCKED", "physical_rules", reasons,
            {"blocked_waves": len(reasons), "snapshot_basis": "suggestion_fields_only"},
        )

    if "wave" in stype or _declared_completion_minutes(body):
        if field_only:
            reasons.append(
                "TWIN_CHAT_FIELD_ONLY_SCOPE: 对话路径自动登记仅执行字段级物理验证，"
                "不做 SimPy/live 快照验证；完整在线物理验证须经 /suggestions 或人工审批复核"
            )
            return _outcome("UNAVAILABLE", "none", reasons, {"snapshot_basis": "field_only_scope"})
        return _validate_wave(
            body, adapter=adapter, snapshot=snapshot, warehouse_code=warehouse_code,
            sim_runner=sim_runner or _default_sim_runner,
            max_snapshot_age_seconds=(
                max_snapshot_age_seconds
                if max_snapshot_age_seconds is not None else _max_snapshot_age_seconds()
            ),
            reasons=reasons,
        )
    if "location" in stype or "reslot" in stype or "from_layer_no" in body or "to_layer_no" in body:
        return _validate_location(body, reasons)
    replenishment_fields = (
        "on_hand" in body and "projected_demand_during_lead_time" in body
    ) or (
        isinstance(body.get("data"), list)
        and any(
            isinstance(row, Mapping)
            and "on_hand" in row
            and "projected_demand_during_lead_time" in row
            for row in body["data"]
        )
    )
    if "replenish" in stype or replenishment_fields:
        return _validate_replenishment(body, reasons)

    reasons.append("TWIN_MODEL_UNAVAILABLE: 该建议类型无对应的在线物理模型，未验证通过")
    return _outcome("UNAVAILABLE", "none", reasons, {"snapshot_basis": "not_applicable"})
