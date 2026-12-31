#!/usr/bin/env python3
"""L1 公开/合成算法基准（第93轮）：只证明机制、约束满足、规模弹性与最优性 gap。

证据分层：
- L1：本脚本输出，固定 seed、代码/参数哈希、可复现脚本与负样本；不得写成客户现场精度承诺；
- L2：本地受控回测（11 标签 / 3 SKU），继续诚实披露 decision_usable=false；
- L3：≥8 周客户真实数据 + G-3/G-4 签字，唯一可解锁真实精度与现场收益的层级。

硬断言：任何 decision_usable / release_allowed / upgrade_ready / evidence_chain_eligible=true
立即崩溃，防止 L1 结果污染 G-1~G-5 与 U1~U5 证据链。
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.forecast.interval_calibration import calibrate_conformal_interval, compare_forecast_models  # noqa: E402
from app.optimization.solver_policy import probe_solver_backend  # noqa: E402
from app.optimization.wave_exact import solve_wave_assignment  # noqa: E402

SEED = 42
GENERATOR_VERSION = "l1-algorithm-benchmark-v2"
OUTPUT = ROOT / "docs" / "ai-fulltest" / "L1_ALGORITHM_BENCHMARK.json"
FORBIDDEN_TRUE = ("decision_usable", "release_allowed", "upgrade_ready", "evidence_chain_eligible")


def assert_l1_isolation(report: dict) -> None:
    def _walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in FORBIDDEN_TRUE and value is True:
                    raise AssertionError(f"L1 基准污染证据链：{key}=true")
                _walk(value)
        elif isinstance(node, list):
            for item in node:
                _walk(item)
    _walk(report)


def _dataset(size: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    return [
        {
            "order_no": f"L1-{size}-{i:03d}",
            "quantity": rng.randint(2, 9),
            "volume_cm3": rng.randint(50, 400),
            "weight_kg": rng.randint(2, 30),
            "skus": [f"SKU-{rng.randint(1, 8)}"],
        }
        for i in range(size)
    ]


def _capacity() -> dict:
    return {
        "max_orders": 6,
        "max_quantity": 20,
        "max_volume_cm3": 1200,
        "max_weight_kg": 100,
    }


def run_benchmark() -> dict:
    probe = probe_solver_backend()
    cases = []
    for size in (8, 12, 20, 40, 60, 120):
        items = _dataset(size, SEED + size)
        result = solve_wave_assignment(
            items, _capacity(), seed=SEED, evidence_layer="L1", time_limit_seconds=6.0
        )
        cases.append({
            "size": size,
            "status": result["status"],
            "solver_backend": result["solver_backend"],
            "solver_status": result["solver_status"],
            "scale_tier": result["scale_tier"],
            "affinity_model": result["affinity_model"],
            "wave_count": result["wave_count"],
            "lower_bound": result["lower_bound"],
            "lb_large_item": result["lower_bound_detail"]["lb_large_item"],
            "lb_clique": result["lower_bound_detail"]["lb_clique"],
            "optimality_gap": result["optimality_gap"],
            "optimality_claim": result["optimality_claim"],
            "constraint_violations": len(result["constraint_violations"]),
            "nodes_explored": result["nodes_explored"],
        })

    rng = random.Random(SEED)
    stable = [10.0 + rng.uniform(-0.5, 0.5) for _ in range(120)]
    drifting = [10.0 + 0.15 * i + rng.uniform(-0.5, 0.5) for i in range(120)]
    intervals = {
        "stable_informative": calibrate_conformal_interval(stable),
        "drift_rejected": calibrate_conformal_interval(drifting),
        "short_series_rejected": calibrate_conformal_interval(stable[:20]),
    }
    actual = [10.0 + rng.uniform(-1, 1) for _ in range(40)]
    model_compare = compare_forecast_models(
        actual, {"mean": [10.0] * 40, "shifted": [10.5] * 40}, seed=SEED
    )
    negative_samples = {
        "uncalibrated_capacity": solve_wave_assignment(_dataset(6, SEED), {"max_orders": 0}),
        "self_over_capacity": solve_wave_assignment(
            [{"order_no": "BIG", "quantity": 999, "volume_cm3": 1, "weight_kg": 1}],
            _capacity(),
        ),
    }
    report = {
        "evidence_layer": "L1",
        "generator_version": GENERATOR_VERSION,
        "seed": SEED,
        "solver_policy_sha256": probe["replay_attribution"]["solver_policy_sha256"],
        "solver_backend": probe["backend"],
        "dependency_probes": probe["dependency_probes"],
        "layer_scope": (
            "L1 机制与约束验证：固定 seed、可复现脚本、负样本；"
            "不构成客户现场精度或收益承诺；L2 本地样例样本不足，"
            "L3 需 ≥8 周客户真实数据 + G-3/G-4 签字。"
        ),
        "wave_optimization_cases": cases,
        "conformal_interval_cases": intervals,
        "model_comparison": model_compare,
        "negative_samples": negative_samples,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
    }
    assert_l1_isolation(report)
    return report


def _hash(payload: dict) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def main() -> None:
    report = run_benchmark()
    dataset = {
        "seed": SEED,
        "generator_version": GENERATOR_VERSION,
        "sizes": [8, 12, 20, 40, 60, 120],
        "capacity": _capacity(),
    }
    report["dataset_sha256"] = _hash(dataset)
    report["report_sha256"] = _hash({k: v for k, v in report.items() if k != "report_sha256"})
    assert_l1_isolation(report)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[L1-benchmark] PASS cases={len(report['wave_optimization_cases'])} "
          f"backend={report['solver_backend']} report={OUTPUT}")
    for case in report["wave_optimization_cases"]:
        print(f"  size={case['size']:>2} waves={case['wave_count']} lb={case['lower_bound']} "
              f"gap={case['optimality_gap']} optimal={case['optimality_claim']} "
              f"violations={case['constraint_violations']}")


if __name__ == "__main__":
    main()
