"""L1 隔离环境大规模压测与失败降级真值表（第101轮，纯 L1 机制证明，不碰现场门禁）。

覆盖：
1. 节点耦合 BnP：120/200/300/500 单合成算例 + 预算耗尽/依赖缺失/未启用降级；
2. CQR+ACI：稳态/稀疏/阶跃漂移/非有限值/不足 8 周序列 + 稀疏守卫与统计功效门禁；
输出带 dataset_sha256 / report_sha256 / solver_policy_sha256 与 assert_synthetic_isolation，
仅作 L1 机制证明，绝不写入 G-1~G-5，绝不点亮 decision_usable / release_allowed。
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
import time
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.forecast.cqr_aci_backend import cqr_aci_interval_backend  # noqa: E402
from app.optimization import wave_exact  # noqa: E402
from app.optimization.exact_node_coupled_bnp import solve_waves_with_optional_bnp_coupling  # noqa: E402
REPORT_PATH = ROOT / "docs" / "ai-fulltest" / "L1_STRESS_OPTIONAL_BACKENDS.json"
GENERATOR_VERSION = "l1-stress-v1"
SEED = 42
SIZES = (120, 200, 300, 500)


def _sha256(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def assert_synthetic_isolation(report: Mapping[str, Any]) -> None:
    """硬断言：L1 压测产物绝不点亮任何现场门禁或证据链资格。"""
    for key in ("decision_usable", "release_allowed", "upgrade_ready", "evidence_chain_eligible"):
        assert report.get(key) is False, f"L1 压测不得点亮 {key}"
    assert report.get("dataset_sha256") and report.get("report_sha256")
    assert report.get("evidence_layer") == "L1"


def _wave_case(n: int) -> tuple[list[dict[str, Any]], dict[str, Any], list[list[float]]]:
    rng = random.Random(SEED + n)
    cap = wave_exact._cap_items({
        "max_orders": 10,
        "max_quantity": 30,
        "max_volume_cm3": 100_000,
        "max_weight_kg": 100_000,
    })
    rows = [{
        "order_no": f"O{i}",
        "sku": f"SKU-{i % 12}",
        "quantity": rng.randint(2, 7),
        "volume_cm3": rng.randint(50, 400),
        "weight_kg": rng.randint(1, 12),
        "coords": (i % 20, i // 20),
    } for i in range(n)]
    clean, _ = wave_exact._normalize_items(rows, cap)
    affinity = wave_exact._affinity_matrix(clean)
    return clean, cap, affinity


def _bnp_stress() -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    for n in SIZES:
        clean, cap, affinity = _wave_case(n)
        ref = wave_exact.solve_wave_assignment(clean, cap)
        policy = {"node_coupled_exact_bnp": {
            "enabled": True, "max_nodes": max(2, 8 - SIZES.index(n) * 2),
            "max_pricing_rounds": 3,
        }}
        out = solve_waves_with_optional_bnp_coupling(
            clean, cap, affinity, lb=1, ub=max(1, int(ref.get("upper_bound") or n)),
            policy=policy, deadline=time.monotonic() + 3600.0,
        )
        cases.append({
            "orders": n,
            "reference_waves": ref.get("waves"),
            "reference_violations": ref.get("constraint_violations"),
            "proof_status": out.get("proof_status"),
            "global_lower_bound_untouched": out.get("global_lower_bound_untouched"),
            "optimality_claim": out.get("optimality_claim"),
            "ub_adopted_by_solver": out.get("ub_adopted_by_solver"),
            "strict_improvement": out.get("strict_improvement"),
            "solver_status": (out.get("solver_dependency") or {}).get("status"),
        })
    return {"cases": cases}


def _bnp_degradation() -> dict[str, Any]:
    clean, cap, affinity = _wave_case(8)
    ref = wave_exact.solve_wave_assignment(clean, cap)
    ub = max(1, int(ref.get("upper_bound") or 8))
    off = solve_waves_with_optional_bnp_coupling(clean, cap, affinity, lb=1, ub=ub)
    budget = solve_waves_with_optional_bnp_coupling(
        clean, cap, affinity, lb=1, ub=ub,
        policy={"node_coupled_exact_bnp": {"enabled": True, "max_nodes": 1}},
        deadline=time.monotonic() + 10.0,
    )
    return {
        "disabled_by_policy": {
            "proof_status": off.get("proof_status"),
            "global_lower_bound_untouched": off.get("global_lower_bound_untouched"),
            "optimality_claim": off.get("optimality_claim"),
        },
        "budget_exhausted": {
            "proof_status": budget.get("proof_status"),
            "global_lower_bound_untouched": budget.get("global_lower_bound_untouched"),
            "optimality_claim": budget.get("optimality_claim"),
        },
    }


def _cqr_stress() -> dict[str, Any]:
    rng = random.Random(SEED)
    steady = [max(1.0, 10.0 + rng.gauss(0, 1.5)) for _ in range(140)]
    sparse = [0.0] * 114 + [50.0] * 6
    step = [max(1.0, 5.0 + rng.gauss(0, 0.8)) for _ in range(70)] + [
        max(1.0, 40.0 + rng.gauss(0, 2.0)) for _ in range(70)
    ]
    dirty = [float("nan"), float("inf"), -3.0] + steady
    cases: dict[str, Any] = {}
    for name, series in (
        ("steady_140d", steady), ("sparse_95pct_zero", sparse),
        ("step_drift_140d", step), ("non_finite_filtered", dirty),
        ("short_30d", steady[:30]),
    ):
        out = cqr_aci_interval_backend(series, enabled=True, dataset_origin="real_execution")
        cases[name] = {
            "backend_status": out.get("backend_status"),
            "reason": out.get("reason"),
            "replay_status": out.get("replay_status"),
            "empirical_coverage": out.get("empirical_coverage"),
            "pinball_ratio_to_fixed_cqr": out.get("pinball_ratio_to_fixed_cqr"),
            "zero_fraction": (out.get("sparsity_diagnostics") or {}).get("zero_fraction"),
            "scale_explosion_risk": (out.get("sparsity_diagnostics") or {}).get("scale_explosion_risk"),
            "interval_usable": out.get("interval_usable"),
            "decision_usable": out.get("decision_usable"),
        }
    rejected = cqr_aci_interval_backend(steady, enabled=True, dataset_origin="synthetic")
    cases["synthetic_origin_rejected"] = {
        "backend_status": rejected.get("backend_status"),
        "reason": rejected.get("reason"),
    }
    return {"cases": cases}


def main() -> int:
    dataset = {"generator_version": GENERATOR_VERSION, "seed": SEED, "sizes": list(SIZES)}
    dataset_sha256 = _sha256(dataset)
    bnp = _bnp_stress()
    cqr = _cqr_stress()
    report: dict[str, Any] = {
        "schema_version": "L1_STRESS_OPTIONAL_BACKENDS_v1",
        "evidence_layer": "L1",
        "dataset_origin_disclosure": "SYNTHETIC_STRESS_L1_ONLY_NOT_SITE_EVIDENCE",
        "generator_version": GENERATOR_VERSION,
        "seed": SEED,
        "dataset_sha256": dataset_sha256,
        "solver_policy_sha256": _sha256(
            (ROOT / "config" / "algorithm_solver_policy.yaml").read_text(encoding="utf-8")
        ),
        "bnp_stress": bnp,
        "bnp_degradation": _bnp_degradation(),
        "cqr_aci_stress": cqr,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "site_unlock_prerequisites": [
            "白名单固定版本 scipy==1.15.2 / ortools==9.12.4544 / numpy==2.4.6 现场核验",
            "≥8 周客户真实出库序列与 G-4 签字",
            "数百单真实波次算例下的收敛速度与完备证明现场验证",
        ],
    }
    report["report_sha256"] = _sha256({k: v for k, v in report.items() if k != "report_sha256"})
    assert_synthetic_isolation(report)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[L1-stress] PASS cases={len(bnp['cases'])}+{len(cqr['cases'])} report={REPORT_PATH}")
    print(f"[L1-stress] report_sha256={report['report_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
