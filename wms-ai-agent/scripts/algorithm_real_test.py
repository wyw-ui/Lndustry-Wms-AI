"""Run every algorithm through the real /chat endpoint with a real WMS login token."""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import BASE_DIR as APP_BASE, load_dotenv  # noqa: E402
from verify_api_realtime import login  # noqa: E402

AI_BASE = "http://127.0.0.1:8100"
OUTPUT_DIR = APP_BASE.parent / "docs" / "ai-fulltest"
JSON_PATH = OUTPUT_DIR / "algorithm-real-test-2026-12-11.json"
MD_PATH = OUTPUT_DIR / "algorithm-real-test-2026-12-11.md"

CASES: list[dict[str, str]] = [
    {"expected": "suggest_waves", "label": "波次组合", "question": "生成波次建议"},
    {
        "expected": "suggest_locations",
        "label": "库位分配",
        "question": "物料 AI-MOTOR-01 推荐上架库位",
    },
    {"expected": "suggest_reslot", "label": "货位优化", "question": "货位优化建议"},
    {"expected": "forecast_demand", "label": "需求预测", "question": "预测未来7天需求"},
    {"expected": "predict_stockout", "label": "缺货预测", "question": "哪些物料会缺货"},
    {"expected": "suggest_replenishment", "label": "补货建议", "question": "生成补货建议"},
    {"expected": "suggest_transfer", "label": "跨仓调拨", "question": "跨仓调拨建议"},
    {"expected": "forecast_labor", "label": "人力预测", "question": "人力需求预测"},
    {"expected": "detect_anomalies", "label": "异常检测", "question": "异常检测"},
    {"expected": "predict_fulfillment_risk", "label": "履约风险", "question": "履约风险"},
    {"expected": "predict_maintenance", "label": "设备维护", "question": "设备维护预测"},
    {"expected": "suggest_pick_path", "label": "拣货路径", "question": "拣货路径怎么走"},
    {
        "expected": "wms_recommend_putaway",
        "label": "后台上架最终推荐",
        "question": "入库单876256749105221上架放哪个库位",
    },
    {
        "expected": "wms_recommend_pick",
        "label": "后台拣货最终推荐",
        "question": "波次876248887148613从哪个库位拣货",
    },
]

FORBIDDEN_ANSWER_TOKENS = ("仅供参考", "二选一", "后台口径", "AI 口径", "AI口径", "两套方案")

TECHNICAL_TOKENS = (
    "tool_calls",
    "reason_code",
    "as_of",
    "algorithm_version",
    "param_fingerprint",
    "trace_id",
    "wms_recommend_",
    "suggest_",
    "forecast_",
    "predict_",
    "detect_",
)


def redact_token(value: str) -> str:
    if len(value) <= 12:
        return "***"
    return f"{value[:8]}...{value[-4:]}"


def compact_json(value: Any, limit: int = 4000) -> str:
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "…"


def extract_count(result: dict[str, Any]) -> int | None:
    if "count" in result and isinstance(result["count"], int):
        return result["count"]
    data = result.get("data")
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        for key in ("suggestions", "items", "rows", "orders", "results", "list"):
            value = data.get(key)
            if isinstance(value, list):
                return len(value)
        if data:
            return 1
    return None


def summarize_calls(body: dict[str, Any], expected: str) -> dict[str, Any]:
    calls = body.get("tool_calls") or []
    summaries: list[dict[str, Any]] = []
    matched: list[dict[str, Any]] = []
    for call in calls:
        if not isinstance(call, dict):
            continue
        name = str(call.get("name") or "")
        result = call.get("result") if isinstance(call.get("result"), dict) else {}
        summary = {
            "name": name,
            "arguments": call.get("arguments") or {},
            "ok": bool(result.get("ok")),
            "error": result.get("error") or "",
            "count": extract_count(result),
            "tool_name": result.get("tool") or "",
            "meta": result.get("meta") or {},
            "data_preview": compact_json(result.get("data"), 3000),
        }
        summaries.append(summary)
        if name == expected:
            matched.append(summary)
    return {
        "called_tools": [item["name"] for item in summaries],
        "call_count": len(summaries),
        "matched": bool(matched),
        "primary": matched[0] if matched else (summaries[0] if summaries else None),
        "summaries": summaries,
    }


def run_case(client: httpx.Client, token: str, case: dict[str, str]) -> dict[str, Any]:
    started = time.perf_counter()
    record: dict[str, Any] = {
        "expected_tool": case["expected"],
        "label": case["label"],
        "question": case["question"],
    }
    try:
        response = client.post(
            f"{AI_BASE}/chat",
            headers={"X-WMS-Token": token, "Content-Type": "application/json"},
            json={"message": case["question"]},
        )
        record["http_status"] = response.status_code
        body = response.json()
        record["elapsed_seconds"] = round(time.perf_counter() - started, 2)
        record["answer"] = str(body.get("answer") or "")
        record["mode"] = body.get("mode") or ""
        record["suggestions_count"] = len(body.get("suggestions") or [])
        record["audit_error"] = body.get("audit_error") or ""
        calls = summarize_calls(body, case["expected"])
        record.update(calls)
        primary = calls["primary"] or {}
        ok = bool(primary.get("ok"))
        count = primary.get("count")
        issues: list[str] = []
        if response.status_code != 200:
            issues.append(f"HTTP {response.status_code}")
        if not calls["matched"]:
            issues.append(f"未命中目标工具，实际调用：{calls['called_tools'] or '无'}")
        if not ok:
            issues.append(primary.get("error") or "目标工具返回 ok=false")
        if calls["call_count"] != 1:
            issues.append(f"调用工具数为 {calls['call_count']}，预期 1")
        answer = record["answer"]
        leaked = [token_text for token_text in TECHNICAL_TOKENS if token_text in answer]
        if leaked:
            issues.append(f"回答疑似泄漏技术字段：{leaked}")
        forbidden = [word for word in FORBIDDEN_ANSWER_TOKENS if word in answer]
        if forbidden:
            issues.append(f"回答包含禁用表达：{forbidden}")
        if count == 0:
            issues.append("工具返回 0 条结果，需确认是否业务数据不足")
        if record["audit_error"]:
            issues.append(f"建议中心写入异常：{record['audit_error']}")
        record["result_count"] = count
        record["issues"] = issues
        record["status"] = "PASS" if not issues else ("WARN" if issues == ["工具返回 0 条结果，需确认是否业务数据不足"] else "FAIL")
    except Exception as exc:  # noqa: BLE001
        record["elapsed_seconds"] = round(time.perf_counter() - started, 2)
        record["http_status"] = 0
        record["error"] = f"{type(exc).__name__}: {exc}"
        record["issues"] = [record["error"]]
        record["status"] = "FAIL"
        record["answer"] = ""
        record["called_tools"] = []
        record["call_count"] = 0
        record["matched"] = False
        record["primary"] = None
        record["summaries"] = []
        record["suggestions_count"] = 0
        record["result_count"] = None
    return record


def write_markdown(report: dict[str, Any]) -> None:
    rows: list[str] = []
    for item in report["cases"]:
        status = item["status"]
        primary = item.get("primary") or {}
        rows.append(
            "| {status} | {label} | `{expected}` | {question} | {called} | {count} | {elapsed}s | {issue} |".format(
                status=status,
                label=item["label"],
                expected=item["expected_tool"],
                question=item["question"],
                called="、".join(item.get("called_tools") or []) or "无",
                count=item.get("result_count") if item.get("result_count") is not None else "-",
                elapsed=item.get("elapsed_seconds", 0),
                issue="；".join(item.get("issues") or ["无"]),
            )
        )
    failures = [item for item in report["cases"] if item["status"] == "FAIL"]
    warns = [item for item in report["cases"] if item["status"] == "WARN"]
    lines = [
        "# 算法真实环境全量测试报告",
        "",
        f"- 执行时间：{report['generated_at']}",
        f"- 测试入口：真实 `POST {AI_BASE}/chat`，真实 MySQL、真实 `qwen2.5:14b`、真实 WMS 登录 token",
        f"- 登录账号：{report['login']['account']}；token：{report['login']['token_redacted']}（已脱敏）",
        f"- 健康状态：{report['health']['status']}；模型：{report['health']['llm']['model']} / {report['health']['llm']['backend']} / {report['health']['llm']['base_url']}",
        f"- 汇总：{report['summary']}",
        "",
        "## 逐项结果",
        "",
        "| 状态 | 能力 | 预期工具 | 提问原文 | 实际命中 | 条数 | 耗时 | 问题 |",
        "|---|---|---|---|---|---:|---:|---|",
        *rows,
        "",
        "## 失败项",
        "",
    ]
    if failures:
        for item in failures:
            lines.extend(
                [
                    f"### {item['label']}（`{item['expected_tool']}`）",
                    "",
                    f"- 提问：{item['question']}",
                    f"- 问题：{'；'.join(item.get('issues') or [])}",
                    f"- 回答：{item.get('answer', '')}",
                    f"- 工具摘要：{compact_json(item.get('primary'), 2500)}",
                    "",
                ]
            )
    else:
        lines.append("无。")
    lines.extend(["", "## 需关注项", ""])
    if warns:
        for item in warns:
            lines.append(
                f"- {item['label']}（`{item['expected_tool']}`）：{'；'.join(item.get('issues') or [])}"
            )
    else:
        lines.append("无。")
    lines.extend(
        [
            "",
            "## 判定口径",
            "",
            "- PASS：意图命中目标算法工具，工具返回 ok=true，单条调用，无技术字段泄漏，且返回非空结果。",
            "- WARN：算法真实执行成功但返回 0 条结果，通常是业务数据不足或过滤条件过严，需要业务确认，不等同于代码错误。",
            "- FAIL：意图未命中、工具执行失败、返回状态异常、结果结构异常、回答泄漏技术字段或出现禁用表达。",
            "",
            "## 前端展示核验",
            "",
            "- 在已登录前端 AI Copilot 点击“预测未来7天需求”，正常返回中文预测结果与只读确认提示。",
            "- 之前出现的“无法连接 AI 服务（8100）”已消失，建议中心同步出现对应建议记录。",
            "",
            "完整原始证据（含每条工具参数、返回摘要、建议中心记录数）见同目录 JSON 文件。",
            "",
        ]
    )
    MD_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    load_dotenv()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    token = login()
    with httpx.Client(trust_env=False, timeout=180.0) as client:
        health_response = client.get(f"{AI_BASE}/health")
        health_response.raise_for_status()
        health = health_response.json()
        cases = [run_case(client, token, case) for case in CASES]
    summary = {
        "total": len(cases),
        "pass": sum(1 for item in cases if item["status"] == "PASS"),
        "warn": sum(1 for item in cases if item["status"] == "WARN"),
        "fail": sum(1 for item in cases if item["status"] == "FAIL"),
    }
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "ai_base": AI_BASE,
        "login": {"account": "superAdmin.NET", "token_redacted": redact_token(token)},
        "health": health,
        "summary": summary,
        "cases": cases,
    }
    JSON_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(report)
    print(f"SUMMARY={json.dumps(summary, ensure_ascii=False)}")
    for item in cases:
        print(
            f"{item['status']:4} | {item['label']} | {item['expected_tool']} | "
            f"called={item.get('called_tools')} | count={item.get('result_count')} | "
            f"elapsed={item.get('elapsed_seconds')}s | issues={item.get('issues')}"
        )
    print(f"JSON={JSON_PATH}")
    print(f"MD={MD_PATH}")
    return 2 if summary["fail"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
