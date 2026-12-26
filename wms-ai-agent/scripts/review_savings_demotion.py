#!/usr/bin/env python
"""第 58 轮 P0-J：SAVINGS 合成降级的人工复核/恢复入口（带审计留痕）。

合成压测降级（basis=synthetic_stress_test, calibrated=false）不是生产永久结论；
本脚本提供受控人工复核与恢复通道，禁止仅凭合成数据永久封死，也禁止无业务签字恢复。

用法：
  python scripts/review_savings_demotion.py --action confirm \
      --reviewer 张三 --business-signoff-ref controlled://acceptance/savings_signoff.pdf \
      --note "确认仅诊断"
  python scripts/review_savings_demotion.py --action restore \
      --reviewer 张三 --business-signoff-ref controlled://acceptance/savings_signoff.pdf \
      --real-backtest-report controlled://acceptance/real_backtest.pdf
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "savings_demotion_review.yaml"


def main() -> int:
    parser = argparse.ArgumentParser(description="SAVINGS 合成降级人工复核/恢复入口")
    parser.add_argument("--action", choices=["confirm", "restore"], required=True)
    parser.add_argument("--reviewer", required=True, help="复核人姓名（必填，留痕）")
    parser.add_argument("--business-signoff-ref", required=True, help="业务签字受控路径")
    parser.add_argument("--real-backtest-report", default="", help="restore 必填：真实回测报告受控路径")
    parser.add_argument("--note", default="", help="复核说明")
    args = parser.parse_args()

    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}
    if cfg.get("synthetic_only_permanent") is not False:
        raise SystemExit("拒绝：synthetic_only_permanent 必须为 false（合成降级不得永久封死）")
    if not args.reviewer.strip() or not args.business_signoff_ref.strip():
        raise SystemExit("拒绝：reviewer 与 business-signoff-ref 均为必填")
    if args.action == "restore" and not args.real_backtest_report.strip():
        raise SystemExit("拒绝：restore 必须提供真实回测报告 --real-backtest-report，禁止凭合成数据恢复")

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    record = {
        "strategy": "SAVINGS",
        "action": args.action,
        "reviewer": args.reviewer.strip(),
        "business_signoff_ref": args.business_signoff_ref.strip(),
        "real_backtest_report": args.real_backtest_report.strip() or None,
        "note": args.note.strip(),
        "reviewed_at": now,
        "previous_status": cfg.get("status"),
        "basis": "synthetic_stress_test",
        "calibrated": False,
        "synthetic_only_permanent": False,
    }
    audit_path = ROOT / str(cfg.get("audit_log") or "docs/ai-fulltest/savings_demotion_review_log.jsonl")
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    cfg["status"] = (
        "restored_for_real_backtest" if args.action == "restore"
        else "diagnostic_only_confirmed"
    )
    cfg["last_review"] = record
    CONFIG.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(json.dumps({"ok": True, "audit_log": str(audit_path), "status": cfg["status"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
