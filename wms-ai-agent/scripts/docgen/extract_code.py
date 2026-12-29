import ast, sys, json
from pathlib import Path

ROOT = Path('.')

# 总览默认只展示每个函数/类的前 20 行核心逻辑（完整实现见源码与《核心算法完整源码.md》），
# 少数承载 fail_closed 关键判定的片段保留 45 行，避免口径锚点被截掉。
DEFAULT_MAX_LINES = 20
KEEP_FULL_LINES = {
    ('app/algorithms/params.py', 'asrs_distance_guard'): 45,
    ('app/algorithms/wave.py', '_physical_diagnostics'): 45,
}

# 精确行区间片段（承载关键判定的源码段，无法由函数前 20 行覆盖）。
# 生成器与 CI 共用同一份真源；anchor 用于检测行号漂移，漂移即报错而非输出错段。
LINE_SPANS = {
    ('app/algorithms/intelligence.py', 'cross_warehouse_shortage_consumption'): (
        1160, 1171, 'shortage_details = _warehouse_shortage_details',
    ),
    ('app/twin/adapters.py', 'opc_ua_read_status_unknown'): (
        268, 299, 'def read_status(',
    ),
}


def extract_lines(path, alias, span):
    """按精确行区间抽取真实源码（含锚点漂移检查），禁止手工摘要。"""
    start, end, anchor = span
    lines = (ROOT / path).read_text(encoding='utf-8').splitlines()
    text = '\n'.join(lines[start - 1:end])
    if anchor not in text:
        raise SystemExit(f'源码行区间漂移：{path}:{start}-{end} 未找到锚点 {anchor!r}')
    return {'start': start, 'end': end, 'shown': (start, end), 'truncated': False, 'text': text}


def extract_all(path, names, max_lines=None):
    """AST 函数/常量抽取 + 精确行区间片段，生成器与 CI 共用。"""
    out = extract(path, names, max_lines=max_lines)
    for (p, alias), span in LINE_SPANS.items():
        if p == path:
            out[alias] = extract_lines(path, alias, span)
    return out


def extract(path, names, max_lines=None):
    """按函数名或模块级赋值名抽取源码片段（含 decorators），返回 dict[name]=(start,end,text)"""
    src = (ROOT / path).read_text(encoding='utf-8')
    lines = src.splitlines()
    tree = ast.parse(src)
    out = {}
    for node in tree.body:
        limit = max_lines or KEEP_FULL_LINES.get((path, getattr(node, 'name', '')), DEFAULT_MAX_LINES)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in names:
            start = node.lineno
            for d in getattr(node, 'decorator_list', []):
                start = min(start, d.lineno)
            end = node.end_lineno
            # 类只取前 limit 行，函数取全部但截断
            show_end = min(end, start + limit - 1)
            text = '\n'.join(lines[start-1:show_end])
            truncated = show_end < end
            out[node.name] = {'start': start, 'end': end, 'shown': (start, show_end), 'truncated': truncated, 'text': text}
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            # 模块级常量表（如 ALLOWED_TRANSITIONS）也要能原样引用。
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and target.id in names:
                    start, end = node.lineno, node.end_lineno
                    show_end = min(end, start + limit - 1)
                    text = '\n'.join(lines[start-1:show_end])
                    out[target.id] = {
                        'start': start, 'end': end, 'shown': (start, show_end),
                        'truncated': show_end < end, 'text': text,
                    }
                    break
    return out

if __name__ == '__main__':
    spec = json.loads(sys.argv[1])
    result = {}
    for path, names in spec.items():
        result[path] = extract(path, names)
    print(json.dumps(result, ensure_ascii=False))
