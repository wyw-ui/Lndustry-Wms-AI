"""从运行中的 MySQL 导出「幂等无损」数据库基线 SQL + manifest。

用途：为 WMS-AI 整体发布包生成可重复导入的数据库基线。
设计原则：
  1. 默认 safe：导出的 SQL 全部幂等化（CREATE TABLE IF NOT EXISTS / INSERT IGNORE），
     不含 DROP TABLE / DROP DATABASE，重复导入不会破坏现场数据。
  2. 排除大日志表数据（sys_log_op / sys_log_ex / sys_log_vis）：仅导结构，
     避免把 5GB 级运行日志打进发布包；生产库现场日志保持在现场。
  3. 凭据从 wms-ai-agent/.env 读取，不硬编码在脚本中；通过临时
     --defaults-extra-file 传给 mysqldump，避免命令行暴露密码。
  4. manifest.json 记录每个文件的 SHA-256、表数、行数估算与关键表清单，
     供一键启动脚本导入后核验。

用法：
  python scripts/prepare_baseline.py [--output release/WMS-AI-AllInOne/database]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT_ENV = ROOT / "wms-ai-agent" / ".env"
DEFAULT_OUTPUT = ROOT / "release" / "WMS-AI-AllInOne" / "database"

DATABASES = ("admin_wms", "admin_wms_biz", "wms_ai_audit")
# 仅保留结构、不导数据的大表（避免 5GB 日志进入发布包）
STRUCTURE_ONLY_TABLES = {
    "admin_wms": ("sys_log_op", "sys_log_ex", "sys_log_vis"),
}
# 导入后必须存在的关键表（按库）
CRITICAL_TABLES = {
    "admin_wms": ("sys_user", "sys_menu", "sys_role", "sys_dict_data"),
    "admin_wms_biz": ("wms_location", "wms_warehouse", "wms_ai_execution_order"),
    "wms_ai_audit": ("ai_suggestion", "ai_approval_log", "ai_executor_dedup"),
}


def read_env(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if not path.exists():
        return result
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        result[k.strip()] = v.strip()
    return result


def find_mysqldump() -> str:
    env_bin = os.environ.get("MYSQLDUMP")
    if env_bin and Path(env_bin).exists():
        return env_bin
    found = shutil.which("mysqldump")
    if found:
        return found
    candidates = sorted(
        Path(r"C:\Program Files\MySQL").glob(r"MySQL Server */bin/mysqldump.exe"),
        reverse=True,
    )
    if candidates:
        return str(candidates[0])
    raise RuntimeError("未找到 mysqldump.exe；请安装 MySQL 8.4 或设置环境变量 MYSQLDUMP")


def find_mysql() -> str:
    found = shutil.which("mysql")
    if found:
        return found
    candidates = sorted(
        Path(r"C:\Program Files\MySQL").glob(r"MySQL Server */bin/mysql.exe"),
        reverse=True,
    )
    if candidates:
        return str(candidates[0])
    raise RuntimeError("未找到 mysql.exe；请安装 MySQL 8.4 或设置环境变量 MYSQL")


def make_defaults_file(user: str, password: str, host: str, port: int) -> Path:
    fd, name = tempfile.mkstemp(prefix="wms-baseline-", suffix=".cnf")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("[client]\n")
        f.write(f"host={host}\n")
        f.write(f"port={port}\n")
        f.write(f"user={user}\n")
        f.write(f"password={password}\n")
    return Path(name)


def run_dump(args: list[str], defaults: Path) -> str:
    cmd = [find_mysqldump(), f"--defaults-extra-file={defaults}", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"mysqldump 失败：{proc.stderr.strip()[:600]}")
    return proc.stdout


def query_rows(mysql_exe: str, defaults: Path, sql: str) -> list[str]:
    cmd = [mysql_exe, f"--defaults-extra-file={defaults}", "-N", "-B", "-e", sql]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"mysql 查询失败：{proc.stderr.strip()[:600]}")
    return [line for line in proc.stdout.splitlines() if line.strip()]


def idempotentize(sql: str, header: str) -> str:
    """将 mysqldump 输出转换为幂等、无破坏性的基线脚本。"""
    # 删除任何 DROP DATABASE / DROP TABLE / DROP VIEW
    sql = re.sub(r"^DROP\s+(?:DATABASE|TABLE|VIEW)\b.*?;\s*$", "", sql, flags=re.M | re.I)
    # CREATE TABLE -> CREATE TABLE IF NOT EXISTS
    sql = re.sub(r"^CREATE\s+TABLE\s+", "CREATE TABLE IF NOT EXISTS ", sql, flags=re.M | re.I)
    # CREATE VIEW -> CREATE OR REPLACE VIEW
    sql = re.sub(r"^CREATE\s+(?!OR\s+REPLACE\s+)VIEW\s+", "CREATE OR REPLACE VIEW ", sql, flags=re.M | re.I)
    # INSERT INTO -> INSERT IGNORE INTO（重复导入不覆盖现场数据）
    sql = re.sub(r"^INSERT\s+INTO\s+", "INSERT IGNORE INTO ", sql, flags=re.M | re.I)
    # 清理多余空行
    sql = re.sub(r"\n{3,}", "\n\n", sql)
    return header + "\n" + sql.lstrip("\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="导出幂等无损数据库基线")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="基线输出目录")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3306)
    args = parser.parse_args()

    env = read_env(AGENT_ENV)
    user = env.get("DB_ROOT_USER", "root")
    password = env.get("DB_ROOT_PASSWORD", "")
    if not password:
        print(f"ERROR: {AGENT_ENV} 缺少 DB_ROOT_PASSWORD", file=sys.stderr)
        return 1

    out_dir = Path(args.output).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    defaults = make_defaults_file(user, password, args.host, args.port)
    mysql_exe = find_mysql()
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        # 连通性与版本校验
        version = query_rows(mysql_exe, defaults, "SELECT VERSION();")[0]
        files: dict[str, dict] = {}
        db_meta: dict[str, dict] = {}

        for db in DATABASES:
            exists = query_rows(
                mysql_exe, defaults,
                f"SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='{db}';",
            )
            if not exists:
                print(f"ERROR: 源库 {db} 不存在，请确认已运行初始化后的 WMS 环境", file=sys.stderr)
                return 1

            tables = query_rows(
                mysql_exe, defaults,
                "SELECT TABLE_NAME FROM information_schema.TABLES "
                f"WHERE TABLE_SCHEMA='{db}' AND TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME;",
            )
            rows_est = query_rows(
                mysql_exe, defaults,
                "SELECT COALESCE(SUM(TABLE_ROWS),0) FROM information_schema.TABLES "
                f"WHERE TABLE_SCHEMA='{db}';",
            )[0]
            missing = [t for t in CRITICAL_TABLES[db] if t not in tables]
            if missing:
                print(f"ERROR: 源库 {db} 缺少关键表 {missing}", file=sys.stderr)
                return 1

            structure_only = STRUCTURE_ONLY_TABLES.get(db, ())
            dump_args = [
                "--single-transaction", "--quick", "--routines", "--triggers", "--events",
                "--hex-blob", "--default-character-set=utf8mb4", "--skip-add-drop-table",
                "--skip-add-locks", "--no-tablespaces", "--set-gtid-purged=OFF",
                "--databases", db,
            ]
            for tbl in structure_only:
                dump_args.extend(["--ignore-table", f"{db}.{tbl}"])
            sql = run_dump(dump_args, defaults)

            if structure_only:
                # 大日志表仅补结构，不带数据
                struct_args = [
                    "--single-transaction", "--no-data", "--default-character-set=utf8mb4",
                    "--skip-add-drop-table", "--skip-add-locks", "--no-tablespaces",
                    "--set-gtid-purged=OFF", "--databases", db,
                    "--tables", *structure_only,
                ]
                sql += "\n" + run_dump(struct_args, defaults)

            header = (
                f"-- WMS-AI 数据库幂等基线：{db}\n"
                f"-- 生成时间：{generated_at}  源库版本：MySQL {version}\n"
                "-- 幂等规则：无 DROP 语句；CREATE TABLE IF NOT EXISTS；INSERT IGNORE INTO\n"
                f"-- 仅导结构的大表：{', '.join(structure_only) or '无'}\n"
                "-- 导入：mysql -h 127.0.0.1 -P 3306 -u root -p < {db}.sql\n\n"
            )
            content = idempotentize(sql, header)
            target = out_dir / f"{db}.sql"
            target.write_text(content, encoding="utf-8")

            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            files[f"{db}.sql"] = {
                "sha256": digest,
                "bytes": target.stat().st_size,
                "tables": len(tables),
                "rows_est": int(rows_est),
                "structure_only_tables": list(structure_only),
            }
            db_meta[db] = {
                "tables": tables,
                "critical_tables": list(CRITICAL_TABLES[db]),
            }
            print(f"[OK] {db}.sql  表={len(tables)}  估算行={rows_est}  大小={target.stat().st_size/1024:.1f}KB")

        manifest = {
            "baseline_version": "1.0.0",
            "generated_at": generated_at,
            "source_mysql_version": version,
            "idempotent": True,
            "destructive_statements": False,
            "rules": [
                "CREATE DATABASE IF NOT EXISTS",
                "CREATE TABLE IF NOT EXISTS",
                "INSERT IGNORE INTO",
                "no DROP DATABASE / DROP TABLE / DROP VIEW",
            ],
            "files": files,
            "databases": db_meta,
        }
        (out_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"[OK] manifest.json -> {out_dir}")
        return 0
    finally:
        defaults.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
