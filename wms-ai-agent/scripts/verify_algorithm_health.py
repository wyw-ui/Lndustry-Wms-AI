"""算法体检：用真实业务库跑核心算法，把硬约束、warnings、数字来源留成证据。

输出：docs/算法体检报告.md
用法：python scripts/verify_algorithm_health.py
"""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
AI = "http://127.0.0.1:8100"

CASES = [
    ("波次组合", "帮我做波次组合建议", "suggest_waves"),
    ("入库库位分配", "物料sku1入库100个，推荐几个上架库位", "suggest_locations"),
    ("货位优化", "给我一些货位优化建议", "suggest_reslot"),
    ("出库拣货路径", "出库拣货路径怎么安排", "suggest_pick_path"),
]


def post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    req = urllib.request.Request(
        AI + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))


def numbers_in(obj: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(obj, dict):
        for value in obj.values():
            found |= numbers_in(value)
    elif isinstance(obj, list):
        for value in obj:
            found |= numbers_in(value)
    elif isinstance(obj, (str, int, float)) and not isinstance(obj, bool):
        found |= set(re.findall(r"\d+(?:\.\d+)?", str(obj)))
    return found


def main() -> None:
    started = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows: list[dict[str, Any]] = []
    for title, question, expected_tool in CASES:
        res = post("/chat", {"message": question})
        calls = [c for c in (res.get("tool_calls") or []) if c.get("name") == expected_tool]
        row: dict[str, Any] = {
            "title": title, "question": question,
            "tool": expected_tool,
            "tool_hit": bool(calls),
        }
        if calls:
            result = calls[0].get("result") or {}
            data = result.get("data")
            meta = result.get("meta") or {}
            row.update({
                "ok": bool(result.get("ok")),
                "arguments": calls[0].get("arguments") or {},
                "data_preview": json.dumps(
                    data[:2] if isinstance(data, list) else data,
                    ensure_ascii=False, indent=2,
                )[:1800],
                "warnings": meta.get("warnings") or [],
                "note": meta.get("note") or "",
            })
            # 回答里的数字必须能在工具结果中找到
            tool_numbers = numbers_in(result)
            answer_numbers = numbers_in(res.get("answer") or "")
            row["unbacked_numbers"] = sorted(answer_numbers - tool_numbers)
        row["answer"] = str(res.get("answer") or "")[:700]
        rows.append(row)
        print(f"[{title}] tool={row['tool_hit']} ok={row.get('ok')} "
              f"unbacked={row.get('unbacked_numbers')}")

    finished = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# 核心算法体检报告（真实业务库）",
        "",
        f"- 开始：{started}",
        f"- 结束：{finished}",
        "- 模型与后端：见 `GET /health`（本报告只记录工具真实返回）",
        "- 说明：本报告只记录工具真实返回与 warnings，不做人工修饰。",
        "",
    ]
    for row in rows:
        lines += [
            f"## {row['title']}",
            "",
            f"- 用户问：{row['question']}",
            f"- 命中工具：{row['tool']} = {row['tool_hit']}",
            f"- 工具执行成功：{row.get('ok')}",
            f"- 工具参数：{json.dumps(row.get('arguments', {}), ensure_ascii=False)}",
            f"- 回答中无工具依据的数字：{row.get('unbacked_numbers')}",
            f"- 工具 note：{row.get('note', '')}",
            f"- warnings：{json.dumps(row.get('warnings', []), ensure_ascii=False)}",
            "",
            "工具返回片段：",
            "",
            "```json",
            row.get("data_preview", ""),
            "```",
            "",
            "回答片段：",
            "",
            row["answer"].replace("\n", " / "),
            "",
        ]
    report = ROOT / "docs/算法体检报告.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n报告：{report}")


if __name__ == "__main__":
    main()
