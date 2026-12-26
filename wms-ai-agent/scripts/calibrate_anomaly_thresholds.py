"""P2-8：任务耗时异常阈值现场校准脚本。

用法：
    python scripts/calibrate_anomaly_thresholds.py --csv durations.csv
    python scripts/calibrate_anomaly_thresholds.py --json durations.json

CSV 需含一列 duration_minutes（或 minutes）；JSON 为数字数组或 {"duration_minutes": [...]}。
只读取真实历史任务耗时，输出 P50/P90/P95/P99、建议 duration_pct 与 min_samples，
绝不伪造现场阈值；最终值须由业务确认后写入 config/algorithm_params.yaml。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path


def quantile(values: list[float], tau: float) -> float:
    ordered = sorted(values)
    pos = max(0, min(len(ordered) - 1, int(round(tau * (len(ordered) - 1)))))
    return ordered[pos]


def load_durations(path: Path) -> list[float]:
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        raw = data.get("duration_minutes", data.get("minutes", data)) if isinstance(data, dict) else data
    else:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        key = next((k for k in ("duration_minutes", "minutes", "elapsed_minutes") if rows and k in rows[0]), None)
        if key is None:
            raise ValueError("CSV 缺少 duration_minutes / minutes 列")
        raw = [row[key] for row in rows]
    values: list[float] = []
    for item in raw:
        try:
            value = float(item)
        except (TypeError, ValueError):
            continue
        if math.isfinite(value) and value >= 0:
            values.append(value)
    return values


def main() -> int:
    parser = argparse.ArgumentParser(description="任务耗时异常阈值现场校准")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--csv", type=Path, help="含 duration_minutes 列的 CSV")
    group.add_argument("--json", type=Path, help="数字数组或含 duration_minutes 的 JSON")
    parser.add_argument("--min-samples", type=int, default=30, help="启用统计基线的最小样本数（默认30）")
    args = parser.parse_args()

    values = load_durations(args.csv or args.json)
    if len(values) < args.min_samples:
        print(f"样本不足：有效 {len(values)} 条 < {args.min_samples}，不建议启用统计基线", file=sys.stderr)
        return 2
    report = {
        "sample_count": len(values),
        "min_samples": args.min_samples,
        "p50": round(quantile(values, 0.50), 2),
        "p90": round(quantile(values, 0.90), 2),
        "p95": round(quantile(values, 0.95), 2),
        "p99": round(quantile(values, 0.99), 2),
        "recommended_anomaly": {
            "enabled": True,
            "mode": "rolling",
            "min_samples": args.min_samples,
            "baseline_window": args.min_samples,
            "duration_pct": 0.95,
        },
        "note": (
            "P95 建议用于中严重度耗时异常；若现场希望只抓极端长尾，改用 0.99。"
            "请业务确认后写入 config/algorithm_params.yaml anomaly.statistical_baseline，"
            "并保留本脚本输出作为校准留痕。"
        ),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
