"""Exhaustive AI frontend-layer test: calls the exact /chat and /form/chat endpoints the UI calls.

Every case is executed against the running 8100 service with a real WMS login token,
so answers, intent routing, table rendering payloads and audit writes are identical
to what a user sees in the browser. Results are written as JSON for the report.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import httpx
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_api_realtime import login  # noqa: E402

AI_BASE = os.environ.get("AI_TEST_BASE", "http://127.0.0.1:8100")
CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
OUT_DIR = Path(
    os.environ.get(
        "AI_TEST_OUT",
        str(Path(__file__).resolve().parents[1] / ".." / ".agent-runs" / "2026-12-09" / "ai-fulltest"),
    )
)

# Patterns that must never leak into a customer-facing answer.
LEAK_PATTERNS = {
    "tool_name": re.compile(r"\b(wms_\w+|suggest_\w+|predict_\w+|forecast_\w+|detect_\w+|query_\w+|list_records|stock_movements|inventory_summary)\b"),
    "code_key": re.compile(r"\b(row_no|col_no|aisleWeight|estimated_distance|method_note|anchor_assumption|early\+|clustering_basis|trend_smoothing|confidence_low_pct|confidence_high_pct)\b"),
    "tech_algo": re.compile(r"(移动平均|平滑趋势|分母\s*early|钳制|TSP\s*greedy|欧氏距离|行列坐标|α\s*=|p\s*<\s*0\.05|\[-?\d+\.\d+\s*,\s*-?\d+\.\d+\])", re.I),
    "internal_word": re.compile(r"(工具列表|function calling|原生调用|原生模式|后台口径|AI口径|二选一|native)"),
    "token_word": re.compile(r"\btoken\b", re.I),
}


def scan_leaks(text: str) -> list[str]:
    hits: list[str] = []
    for name, pattern in LEAK_PATTERNS.items():
        m = pattern.search(text or "")
        if m:
            hits.append(f"{name}:{m.group(0)[:40]}")
    return hits


def load_examples() -> dict[str, list[str]]:
    with open(CONFIG_DIR / "intent_examples.yaml", "r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    tools = cfg.get("tools") or {}
    result: dict[str, list[str]] = {}
    for name, examples in tools.items():
        if not isinstance(examples, list):
            continue
        # Pick up to 3 representative phrasings per tool.
        picked = [str(x).strip() for x in examples if str(x).strip()][:3]
        result[name] = picked
    return result


def post_chat(client: httpx.Client, token: str, message: str) -> dict:
    r = client.post(
        f"{AI_BASE}/chat",
        json={"message": message},
        headers={"X-WMS-Token": token},
        timeout=180,
    )
    if r.status_code != 200:
        return {"ok": False, "status": r.status_code, "answer": r.text[:300]}
    body = r.json()
    answer = str(body.get("answer") or "")
    tool_names = []
    for call in body.get("tool_calls") or []:
        tn = call.get("tool") or call.get("name") or ""
        if tn:
            tool_names.append(tn)
    return {
        "ok": True,
        "answer": answer,
        "tools": tool_names,
        "leaks": scan_leaks(answer),
        "suggestions": len(body.get("suggestions") or []),
        "chars": len(answer),
    }


def post_form_chat(client: httpx.Client, message: str, mode: str = "") -> dict:
    payload: dict = {"message": message}
    if mode:
        payload["mode"] = mode
    r = client.post(f"{AI_BASE}/form/chat", json=payload, timeout=180)
    if r.status_code != 200:
        return {"ok": False, "status": r.status_code, "answer": r.text[:300]}
    body = r.json()
    answer = str(body.get("answer") or "")
    return {
        "ok": True,
        "form": body.get("form_key") or "",
        "title": body.get("title") or "",
        "mode": body.get("mode") or "",
        "ready": bool(body.get("ready")),
        "missing": [m.get("label") for m in (body.get("missing") or [])],
        "answer": answer,
        "leaks": scan_leaks(answer),
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    token = login()
    client = httpx.Client(trust_env=False, timeout=200)

    scope = os.environ.get("AI_TEST_SCOPE", "all").strip().lower()
    try:
        health = client.get(f"{AI_BASE}/health", timeout=10).json()
        model_name = str((health.get("llm") or {}).get("model") or "unknown")
    except Exception:
        model_name = "unknown"

    report: dict = {
        "run_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model": model_name,
        "scope": scope,
        "tool_questions": [],
        "form_cases": [],
        "summary": {},
    }

    if scope in ("all", "questions"):
        examples = load_examples()
        print(f"[INFO] tools={len(examples)}")

        # 1) Representative questions for every tool.
        for tool, questions in examples.items():
            for q in questions:
                res = post_chat(client, token, q)
                report["tool_questions"].append({"group": tool, "question": q, **res})
                flag = "OK " if res.get("ok") and not res.get("leaks") else "BAD"
                print(f"[{flag}] {tool:22s} | {q[:24]:24s} | tools={res.get('tools')} leaks={res.get('leaks')}")
                time.sleep(0.2)

    if scope in ("all", "forms"):
        with open(CONFIG_DIR / "form_definitions.yaml", "r", encoding="utf-8") as fh:
            form_cfg = yaml.safe_load(fh)
        forms = form_cfg.get("forms") or {}
        print(f"[INFO] forms={len(forms)}")
        for key, cfg in forms.items():
            title = str(cfg.get("title") or key)
            for mode, verb in (("create", "我要新增"), ("update", "我要修改")):
                msg = f"{verb}{title}"
                res = post_form_chat(client, msg, mode="")
                expected_form = key
                row = {"expected_form": key, "title": title, "intent_mode": mode, "question": msg, **res}
                report["form_cases"].append(row)
                ok = res.get("ok") and res.get("form") == expected_form and res.get("mode") == mode
                flag = "OK " if ok else "BAD"
                print(f"[{flag}] form {mode:6s} {key:22s} -> form={res.get('form')} mode={res.get('mode')}")
                time.sleep(0.15)

    total_q = report["tool_questions"]
    total_f = report["form_cases"]
    bad_q = [x for x in total_q if not x.get("ok") or x.get("leaks")]
    bad_f = [x for x in total_f if not x.get("ok") or x.get("mode") != x.get("intent_mode") or x.get("form") != x.get("expected_form")]
    report["summary"] = {
        "tool_question_total": len(total_q),
        "tool_question_bad": len(bad_q),
        "form_case_total": len(total_f),
        "form_case_bad": len(bad_f),
    }

    out = OUT_DIR / ("exhaustive-run.json" if scope == "all" else f"exhaustive-run-{scope}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(f"[DONE] wrote {out}")
    print(f"[SUMMARY] questions={len(total_q)} bad={len(bad_q)} forms={len(total_f)} bad={len(bad_f)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
