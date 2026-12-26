"""非阻断技术债报告：检测 app/ 下的空 docstring 与「body 仅含空 docstring」的可疑定义。

设计：
- 退出码恒为 0（非阻断），只打印报告，供 CI 的 non-blocking 步骤采集；
- 空 docstring 本身不影响运行（Python 允许），但会误导读者以为有说明，故纳入可见技术债；
- 区分两类：
  1) body 还有其他语句但带空 docstring（冗余，建议删除该行）；
  2) body 仅含空 docstring（函数/类体实际为空，建议用 ... 或 pass，abstractmethod 除外）。
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"


def _docstring_node(node: ast.AST) -> ast.Expr | None:
    body = getattr(node, "body", None)
    if not body or not isinstance(body[0], ast.Expr):
        return None
    value = body[0].value
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return body[0]
    return None


def _is_empty_docstring(expr: ast.Expr) -> bool:
    return bool(expr.value.value.strip() == "")  # type: ignore[attr-defined]


def _is_abstract(node: ast.AST) -> bool:
    for decorator in getattr(node, "decorator_list", []):
        text = ast.unparse(decorator)
        if "abstractmethod" in text:
            return True
    return False


def main() -> int:
    issues: list[str] = []
    for path in sorted(APP_DIR.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            expr = _docstring_node(node)
            if expr is None or not _is_empty_docstring(expr):
                continue
            body = getattr(node, "body", [])
            only_docstring = len(body) == 1
            kind = "body-only" if only_docstring else "redundant"
            if only_docstring and _is_abstract(node):
                kind = "abstractmethod-stub"
            label = getattr(node, "name", "<module>")
            issues.append(f"{path.relative_to(APP_DIR.parent)}:{node.lineno} [{kind}] {label}")

    if issues:
        print(f"[empty-docstring-report] 发现 {len(issues)} 处空 docstring（非阻断，建议清理）：")
        for item in issues:
            print(f"  {item}")
    else:
        print("[empty-docstring-report] 未发现空 docstring，技术债已清零。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
