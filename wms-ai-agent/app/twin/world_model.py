"""仓库世界模型（第 64 轮）：状态与对账层，仅计算、不写业务库、不进建议中心。

分层边界（config/world_model_contract.yaml 为真源）：
  World Model = 状态与对账层；Agent = 受控决策层；TAMP/车队调度 = WCS/RCS 执行层。
核心原则：Physical World ≠ Digital Record —— 感知与 WMS 记录不一致时产出阻断性差异事件，
而不是把感知直接写成库位事实；来源未显式声明为已认可真实来源（ACCEPTED_REAL_SOURCES）时一律 fail-closed。
"""
from __future__ import annotations

from typing import Any

LAYER_BOUNDARY = {
    "world_model": "状态与对账层：融合显式声明来源的 WMS 快照与设备/感知信号，回答物理世界与数字记录是否一致",
    "agent": "受控决策层：27 只读工具 + audit_only 执行器 + 前端决策护栏，仅产出建议与审计留痕",
    "execution": "WCS / RCS / TAMP 执行层：车队调度与 SLAM 导航由现场系统负责，本项目不自建 SLAM、不直接下发调度",
    "self_built_slam": False,
    "direct_fleet_dispatch": False,
}

# 与 app/twin/adapters.py::OpcUaSignalAdapter.read_status 的 is_real 集合逐字对齐，
# 仍要求后台显式声明来源，绝不默认 real。
ACCEPTED_REAL_SOURCES = ("real", "real_http", "opc_ua_real", "real_opc_ua")
NON_REAL_SOURCES = ("unknown", "simulation", "sample", "unconnected")
DIVERGENCE_TYPES = (
    "physical_location_conflict",
    "physical_pallet_conflict",
    "source_not_explicitly_declared",
)


def _blocking_event(divergence_type: str, reason: str, **details: Any) -> dict[str, Any]:
    # 固定阻断字段置于 **details 之后，确保任何调用方都无法覆盖 fail-closed 语义。
    return {
        **details,
        "divergence_detected": True,
        "divergence_type": divergence_type,
        "reason": reason,
        "blocking": True,
        "suggestion_center_whitelisted": False,
        "auto_approve_allowed": False,
        "fail_closed": True,
        "write_to_wms_business_tables": False,
    }


def evaluate_physical_digital_divergence(
    observation: dict[str, Any], wms_record: dict[str, Any]
) -> dict[str, Any]:
    """对账单条物理观测与 WMS 记录；纯函数，不写库、不进建议中心。

    observation: {source, location_code, pallet_id}
    wms_record:  {location_code, pallet_id}
    """
    source = str(observation.get("source") or "").strip().lower()
    if source not in ACCEPTED_REAL_SOURCES:
        return _blocking_event(
            "source_not_explicitly_declared",
            f"物理观测未显式声明为已认可真实来源（{ '/'.join(ACCEPTED_REAL_SOURCES) }），拒绝作为物理事实参与对账（与 OPC UA source=unknown 同构，绝不默认 real）",
            declared_source=source or "unknown",
        )
    obs_loc = str(observation.get("location_code") or "").strip()
    wms_loc = str(wms_record.get("location_code") or "").strip()
    obs_pallet = str(observation.get("pallet_id") or "").strip()
    wms_pallet = str(wms_record.get("pallet_id") or "").strip()
    if obs_loc and wms_loc and obs_loc != wms_loc:
        return _blocking_event(
            "physical_location_conflict",
            "Physical World ≠ Digital Record：物理观测库位与 WMS 记录冲突，阻断并交人工核查，不直接改写库位",
            observed_location_code=obs_loc,
            wms_location_code=wms_loc,
            observed_pallet_id=obs_pallet,
            wms_pallet_id=wms_pallet,
        )
    if obs_pallet and wms_pallet and obs_pallet != wms_pallet:
        return _blocking_event(
            "physical_pallet_conflict",
            "Physical World ≠ Digital Record：物理观测托盘与 WMS 记录冲突，阻断并交人工核查，不直接改写库存",
            observed_location_code=obs_loc,
            wms_location_code=wms_loc,
            observed_pallet_id=obs_pallet,
            wms_pallet_id=wms_pallet,
        )
    return {
        "divergence_detected": False,
        "divergence_type": None,
        "reason": (
            f"在显式声明已认可真实来源（{'/'.join(ACCEPTED_REAL_SOURCES)}）的观测范围内，"
            "物理观测与 WMS 记录未发现冲突；仍需现场逐条验收，不构成现场精度认证"
        ),
        "blocking": False,
        "suggestion_center_whitelisted": False,
        "auto_approve_allowed": False,
        "fail_closed": False,
        "write_to_wms_business_tables": False,
        "declared_source": source,
        "observed_location_code": obs_loc,
        "wms_location_code": wms_loc,
        "observed_pallet_id": obs_pallet,
        "wms_pallet_id": wms_pallet,
    }


def world_model_status() -> dict[str, Any]:
    """返回世界模型分层边界与当前能力状态；所有能力按源码实际值声明。"""
    return {
        "layer_boundary": dict(LAYER_BOUNDARY),
        "principle": "Physical World ≠ Digital Record",
        "divergence_policy": {
            "blocking": True,
            "suggestion_center_whitelisted": False,
            "auto_approve_allowed": False,
            "fail_closed": True,
            "write_to_wms_business_tables": False,
            "divergence_types": list(DIVERGENCE_TYPES),
            "accepted_real_sources": list(ACCEPTED_REAL_SOURCES),
            "source_truth": "app/twin/adapters.py::OpcUaSignalAdapter.read_status（未显式声明 source/data_source 返回 unknown，绝不默认 real）",
        },
        "prediction_feedback_loop": {
            "simulation_engine": "simpy",
            "calibration_limits_truth": "app/simulation/engine.py::CALIBRATION_LIMITS",
            "calibrated": False,
            "dock_capacity_truth": "app/simulation/engine.py::run_simulation(dock_capacity)",
            "simulation_purpose_truth": "app/main.py::/simulation/scenarios（内部仿真测试台：对真实快照做离散事件推演，结果不写入 WMS）",
            "history_truth": "app/simulation/history.py::SimulationHistory（进程内存储，重启清空）",
            "real_execution_feedback": "not_connected",
            "auto_pipeline_built": False,
            "write_back_to_wms": False,
            "real_data_requirement": ">=8 周真实标签回测与现场执行结果回填后方可校准与验证预测",
        },
        "memory_and_prediction": {
            "historical_state_store": "not_built",
            "temporal_pattern_mining": "not_built",
            "current_decision_quality": "待真实数据验收，不得称已通过现场交付验收",
        },
    }
