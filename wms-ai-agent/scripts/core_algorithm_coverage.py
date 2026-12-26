# -*- coding: utf-8 -*-
"""P3-D：核心算法真实行覆盖率（纯标准库 trace + 字节码 co_lines，无需 pytest-cov）。

用法：
  python scripts/core_algorithm_coverage.py            # 输出 JSON
  python scripts/core_algorithm_coverage.py --write    # 同时写 docs/核心算法行覆盖率报告.md

口径：运行核心算法相关 pytest 子集，用 trace 记录实际执行到的源码行，
与编译产物 co_lines 给出的可执行行集合对比，给出真实行覆盖率。
不把「用例数」冒充「行覆盖率」，不虚报未测模块。
"""
from __future__ import annotations

import argparse
import json
import sys
import trace as py_trace
import types
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TARGETS = (
    "app/algorithms/wave.py",
    "app/algorithms/slotting.py",
    "app/algorithms/reslot.py",
    "app/algorithms/intelligence.py",
    "app/algorithms/params.py",
    "app/algorithms/intermittent.py",
    "app/algorithms/forecast_quality.py",
)

TEST_FILES = (
    "tests/test_algorithm_backtest.py",
    "tests/test_algorithm_review_fixes.py",
    "tests/test_algorithm_review_round13.py",
    "tests/test_algorithms.py",
    "tests/test_round35_review_fixes.py",
    "tests/test_round36_review_fixes.py",
    "tests/test_round37_review_fixes.py",
    "tests/test_round39_review_fixes.py",
    "tests/test_round40_review_fixes.py",
)


def executable_lines(path: Path) -> set[int]:
    """用编译产物的 co_lines 枚举真实可执行源码行（排除注释/空行/纯 docstring）。"""
    source = path.read_text(encoding="utf-8")
    code = compile(source, str(path), "exec")
    lines: set[int] = set()

    def walk(co: types.CodeType) -> None:
        for _, _, lineno in co.co_lines():
            if lineno:
                lines.add(lineno)
        for const in co.co_consts:
            if isinstance(const, types.CodeType):
                walk(const)

    walk(code)
    return lines


def measure() -> dict[str, Any]:
    tracer = py_trace.Trace(count=True, trace=False)

    def _run() -> int:
        return int(pytest.main(["-q", *TEST_FILES]))

    exit_code = tracer.runfunc(_run)
    counts = tracer.results().counts
    # trace.Results.counts 的 key 是 (filename, lineno) 元组
    by_file: dict[str, set[int]] = {}
    for (filename, lineno), _hits in counts.items():
        if filename.startswith("<"):
            continue
        by_file.setdefault(str(Path(filename).resolve()).lower(), set()).add(lineno)
    rows: list[dict[str, Any]] = []
    total_exec = total_hit = 0
    for rel in TARGETS:
        path = ROOT / rel
        executable = executable_lines(path)
        executed = {
            lineno for lineno in by_file.get(str(path.resolve()).lower(), set())
            if lineno in executable
        }
        total = len(executable)
        hit = len(executed)
        total_exec += total
        total_hit += hit
        rows.append({
            "file": rel,
            "executable_lines": total,
            "covered_lines": hit,
            "coverage_pct": round(hit / total * 100, 2) if total else 0.0,
            "uncovered_lines": sorted(executable - executed),
        })
    return {
        "method": "标准库 trace + 字节码 co_lines（运行核心算法 pytest 子集）",
        "pytest_exit_code": int(exit_code),
        "test_files": list(TEST_FILES),
        "overall_executable_lines": total_exec,
        "overall_covered_lines": total_hit,
        "overall_coverage_pct": round(total_hit / total_exec * 100, 2) if total_exec else 0.0,
        "files": rows,
    }


def write_report(report: dict[str, Any]) -> None:
    lines = [
        "# 核心算法行覆盖率报告（当前批次）",
        "",
        f"- 测量方法：{report['method']}",
        f"- 核心算法测试子集：{len(report['test_files'])} 个文件，pytest 退出码 {report['pytest_exit_code']}",
        f"- 总体行覆盖率：**{report['overall_covered_lines']}/{report['overall_executable_lines']} = {report['overall_coverage_pct']}%**",
        "",
        "| 模块 | 可执行行 | 已覆盖行 | 行覆盖率 |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in report["files"]:
        lines.append(
            f"| `{row['file']}` | {row['executable_lines']} | {row['covered_lines']} | {row['coverage_pct']}% |"
        )
    lines.extend([
        "",
        "## 口径说明",
        "",
        "- 本环境无法安装 pytest-cov（无 PyPI 可达性），改用 Python 标准库 `trace` 与编译产物 `co_lines` 测量真实执行行，未虚报任何数字。",
        "- 分母为模块编译产物的全部可执行行（不含注释、空行、docstring）；分子为测试子集实际执行命中的行。",
        "- 未覆盖行不代表功能缺失，代表当前核心算法测试子集未触达的分支（如异常路径、现场标定分支），须按《算法假设与业务确认清单》在现场数据上继续补充。",
        "- 用例分类统计与防幻觉四层对抗集分布见《测试覆盖度量化报告.md》。",
        "",
    ])
    out = ROOT / "docs" / "核心算法行覆盖率报告.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"已写入 {out}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = measure()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.write:
        write_report(report)


if __name__ == "__main__":
    main()
