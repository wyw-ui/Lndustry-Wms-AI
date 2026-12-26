"""在临时测试库验证数据库基线「空库全量导入 + 幂等重跑」，不触碰现场库。

用法：python scripts/verify_baseline_import.py
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "release" / "WMS-AI-AllInOne" / "database"
MYSQL = Path(r"C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe")
ENV = ROOT / "wms-ai-agent" / ".env"
DBS = {
    "admin_wms": "admin_wms_verify",
    "admin_wms_biz": "admin_wms_biz_verify",
    "wms_ai_audit": "wms_ai_audit_verify",
}
EXPECT = {"admin_wms": "62", "admin_wms_biz": "61", "wms_ai_audit": "8"}


def read_env() -> dict[str, str]:
    out = {}
    for line in ENV.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def main() -> int:
    env = read_env()
    # MySQL 客户端对 defaults-extra-file 的非 ASCII 路径支持不佳，使用系统临时目录
    tmp = Path(tempfile.mkdtemp(prefix="wms-verify-"))
    cnf = tmp / "client.cnf"
    cnf.write_text(
        "[client]\nhost=127.0.0.1\nport=3306\n"
        f"user={env['DB_ROOT_USER']}\npassword={env['DB_ROOT_PASSWORD']}\n",
        encoding="utf-8",
    )

    def query(sql: str) -> str:
        p = subprocess.run(
            [str(MYSQL), f"--defaults-extra-file={cnf}", "-N", "-B", "-e", sql],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if p.returncode != 0:
            raise RuntimeError(p.stderr.strip()[:500])
        return p.stdout.strip()

    def feed(sql_file: Path) -> None:
        with sql_file.open("rb") as fh:
            p = subprocess.run(
                [str(MYSQL), f"--defaults-extra-file={cnf}", "--default-character-set=utf8mb4"],
                stdin=fh, capture_output=True,
            )
        if p.returncode != 0:
            raise RuntimeError(p.stderr.decode("utf-8", "replace")[:500])

    try:
        for dst in DBS.values():
            query(f"DROP DATABASE IF EXISTS `{dst}`; CREATE DATABASE `{dst}` DEFAULT CHARSET utf8mb4;")
        for pass_no in (1, 2):
            for src, dst in DBS.items():
                sql = (BASELINE / f"{src}.sql").read_text(encoding="utf-8")
                sql = sql.replace(
                    f"CREATE DATABASE IF NOT EXISTS `{src}`",
                    f"CREATE DATABASE IF NOT EXISTS `{dst}`",
                ).replace(f"USE `{src}`;", f"USE `{dst}`;")
                target = tmp / f"{dst}-pass{pass_no}.sql"
                target.write_text(sql, encoding="utf-8")
                feed(target)
            counts = {
                src: query(
                    "SELECT COUNT(*) FROM information_schema.TABLES "
                    f"WHERE TABLE_SCHEMA='{dst}' AND TABLE_TYPE='BASE TABLE';"
                )
                for src, dst in DBS.items()
            }
            print(f"PASS{pass_no} table_counts={counts}")
            assert counts == EXPECT, f"表数不符：{counts} != {EXPECT}"
        print("EMPTY_DB_IDEMPOTENT_IMPORT=PASS")
        return 0
    finally:
        for dst in DBS.values():
            try:
                query(f"DROP DATABASE IF EXISTS `{dst}`;")
            except Exception:
                pass
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
