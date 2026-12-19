import ast, sys, json
from pathlib import Path

ROOT = Path('.')

def extract(path, names, max_lines=45):
    """按函数名或模块级赋值名抽取源码片段（含 decorators），返回 dict[name]=(start,end,text)"""
    src = (ROOT / path).read_text(encoding='utf-8')
    lines = src.splitlines()
    tree = ast.parse(src)
    out = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in names:
            start = node.lineno
            for d in getattr(node, 'decorator_list', []):
                start = min(start, d.lineno)
            end = node.end_lineno
            # 类只取前 max_lines 行，函数取全部但截断
            show_end = min(end, start + max_lines - 1)
            text = '\n'.join(lines[start-1:show_end])
            truncated = show_end < end
            out[node.name] = {'start': start, 'end': end, 'shown': (start, show_end), 'truncated': truncated, 'text': text}
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            # 模块级常量表（如 ALLOWED_TRANSITIONS）也要能原样引用。
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and target.id in names:
                    start, end = node.lineno, node.end_lineno
                    show_end = min(end, start + max_lines - 1)
                    text = '\n'.join(lines[start-1:show_end])
                    out[target.id] = {
                        'start': start, 'end': end, 'shown': (start, show_end),
                        'truncated': show_end < end, 'text': text,
                    }
                    break
    return out

spec = json.loads(sys.argv[1])
result = {}
for path, names in spec.items():
    result[path] = extract(path, names)
print(json.dumps(result, ensure_ascii=False))
