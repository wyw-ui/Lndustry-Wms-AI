# -*- coding: utf-8 -*-
"""UTF-8 文件名安全的 zip 归档器（替代 Windows bsdtar 的 OEM 中文名编码）。

用法：
  python make_zip.py <目录包根> <输出zip路径>

Windows 自带 bsdtar 写 zip 时不对非 ASCII 文件名设置 UTF-8 标志位（0x800），
中文文档名在 zip 中央目录中变成 CP437/OEM 乱码，部署解压后文件名损坏、
新鲜度校验误报 MISSING。本脚本用 Python zipfile 逐文件写入，
非 ASCII 文件名自动置 UTF-8 flag，并自检关键文件条目名。
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path


def build_zip(root: Path, output: Path) -> int:
    if not root.is_dir():
        raise SystemExit(f"目录包不存在: {root}")
    if output.exists():
        output.unlink()
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            # 不删除历史文件，仅在归档阶段排除 pytest 临时目录与缓存
            if any(part.startswith(".pytest_tmp_") or part in {"__pycache__", ".pytest_cache"}
                   for part in rel.parts):
                continue
            arcname = path.relative_to(root.parent).as_posix()
            zf.write(path, arcname)
            count += 1
    # 自检：UTF-8 标志与非 ASCII 文件名可读
    with zipfile.ZipFile(output) as zf:
        bad = [
            i.filename for i in zf.infolist()
            if not (i.flag_bits & 0x800) and any(ord(c) > 127 for c in i.filename)
        ]
        if bad:
            raise SystemExit(f"存在未标记 UTF-8 的非 ASCII zip 条目: {bad[:5]}")
    print(f"[make-zip] UTF-8 zip OK: {output}  文件数={count}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("用法: python make_zip.py <目录包根> <输出zip路径>")
    sys.exit(build_zip(Path(sys.argv[1]), Path(sys.argv[2])))
