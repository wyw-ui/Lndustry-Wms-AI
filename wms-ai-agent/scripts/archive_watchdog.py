"""审计归档定时任务守护：常驻计算下次周日 02:00，到点执行 archive_audit.py。

设计约束：
- 默认调度显式 ``--apply --days 90``；watchdog ``--dry-run`` 时透传 ``--dry-run``，
  由 archive_audit.py 保证不写库。
- 执行归档前必须存在 24 h 内的审计库备份（.agent-runs/backups/*wms_ai_audit*），
  否则跳过并留下显式告警，绝不静默。
- 循环内任何异常都被记录而不会终止进程；调度与备份检查均为可单测的纯函数。
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import load_dotenv  # noqa: E402

WORKSPACE_ROOT = ROOT.parent
DEFAULT_BACKUP_DIR = WORKSPACE_ROOT / ".agent-runs" / "backups"
DEFAULT_LOG = ROOT / ".archive-watchdog.log"
BACKUP_KEYWORD = "wms_ai_audit"
SCHEDULE_WEEKDAY = 6  # datetime.weekday(): 周一=0 ... 周日=6
SCHEDULE_HOUR = 2
DEFAULT_DAYS = 90
DEFAULT_TIMEOUT_SECONDS = 1800


def next_sunday_2am(now: datetime | None = None) -> datetime:
    """返回严格晚于 now 的下一次周日 02:00（系统本地时间）。"""
    now = now or datetime.now()
    days_until_sunday = (SCHEDULE_WEEKDAY - now.weekday()) % 7
    target = (now + timedelta(days=days_until_sunday)).replace(
        hour=SCHEDULE_HOUR, minute=0, second=0, microsecond=0
    )
    if target <= now:
        target += timedelta(days=7)
    return target


def check_backup(
    backup_dir: Path = DEFAULT_BACKUP_DIR,
    *,
    now: datetime | None = None,
    max_age_hours: float = 24.0,
) -> tuple[bool, str]:
    """检查审计库备份：存在且修改时间在 max_age_hours 内才允许归档。

    返回 (是否通过, 面向日志的说明)。只读取文件元数据，不接触数据库。
    """
    now = now or datetime.now()
    directory = Path(backup_dir)
    if not directory.is_dir():
        return False, f"备份目录不存在：{directory}（未执行归档）"

    candidates = [
        path for path in directory.rglob(f"*{BACKUP_KEYWORD}*") if path.is_file()
    ]
    if not candidates:
        return False, (
            f"备份缺失：{directory} 下未找到文件名含 {BACKUP_KEYWORD} 的备份（未执行归档）"
        )

    latest = max(candidates, key=lambda path: path.stat().st_mtime)
    modified = datetime.fromtimestamp(latest.stat().st_mtime, tz=now.tzinfo)
    age_hours = (now - modified).total_seconds() / 3600.0
    if age_hours < 0:
        return True, (
            f"备份时间异常（未来 {-age_hours:.1f} h，按有效处理）：{latest}"
        )
    if age_hours > max_age_hours:
        return False, (
            f"备份过期：{latest} 修改于 {modified:%Y-%m-%d %H:%M:%S}，"
            f"已 {age_hours:.1f} h（上限 {max_age_hours:g} h，未执行归档）"
        )
    return True, f"备份有效：{latest}（{age_hours:.1f} h 内）"


def append_log(message: str, log_path: Path = DEFAULT_LOG) -> None:
    """以追加方式写日志；日志目录不存在时自动创建。"""
    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}\n")


def build_archive_command(
    days: int = DEFAULT_DAYS,
    *,
    dry_run: bool = False,
    python_exe: str | None = None,
) -> list[str]:
    """构造归档子进程命令；dry-run 时不带 --apply，改为显式 --dry-run。"""
    command = [python_exe or sys.executable, str(ROOT / "scripts" / "archive_audit.py")]
    command.append("--dry-run" if dry_run else "--apply")
    command.extend(["--days", str(int(days))])
    return command


def run_archive_once(
    *,
    days: int = DEFAULT_DAYS,
    dry_run: bool = False,
    backup_dir: Path = DEFAULT_BACKUP_DIR,
    log_path: Path = DEFAULT_LOG,
    log_fn: Callable[[str], None] | None = None,
    runner: Callable[..., Any] = subprocess.run,
    python_exe: str | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> bool:
    """执行一次归档流程（备份前置检查 -> 子进程 -> 日志），不抛异常。"""
    log = log_fn or (lambda message: append_log(message, log_path))
    passed, detail = check_backup(backup_dir)
    log(f"备份前置检查：{detail}")
    if not passed:
        log("告警：备份缺失或过期，跳过归档，未执行 archive_audit.py，未写库")
        return False

    command = build_archive_command(days, dry_run=dry_run, python_exe=python_exe)
    log("执行归档命令：" + " ".join(command))
    try:
        completed = runner(
            command,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except Exception as exc:  # 子进程异常也不能拖垮常驻进程
        log(f"告警：归档进程执行失败：{exc}")
        return False

    for stream_name, text in (("stdout", completed.stdout), ("stderr", completed.stderr)):
        if text and str(text).strip():
            log(f"归档 {stream_name}:\n{str(text).rstrip()}")
    log(f"归档进程返回码：{completed.returncode}")
    return int(completed.returncode) == 0


def run_loop(
    *,
    days: int = DEFAULT_DAYS,
    dry_run: bool = False,
    backup_dir: Path = DEFAULT_BACKUP_DIR,
    log_path: Path = DEFAULT_LOG,
    log_fn: Callable[[str], None] | None = None,
    now_fn: Callable[[], datetime] = datetime.now,
    sleep_fn: Callable[[float], None] = time.sleep,
    run_once_fn: Callable[[], bool] | None = None,
    max_iterations: int | None = None,
    error_backoff_seconds: float = 60.0,
) -> None:
    """常驻调度循环；依赖可注入以便单测（不真 sleep、不真连库）。"""
    log = log_fn or (lambda message: append_log(message, log_path))
    if run_once_fn is None:
        run_once_fn = lambda: run_archive_once(  # noqa: E731
            days=days,
            dry_run=dry_run,
            backup_dir=backup_dir,
            log_path=log_path,
            log_fn=log,
        )

    iterations = 0
    while max_iterations is None or iterations < max_iterations:
        iterations += 1
        try:
            now = now_fn()
            target = next_sunday_2am(now)
            delay = max(0.0, (target - now).total_seconds())
            log(f"下次归档时间：{target:%Y-%m-%d %H:%M:%S}，等待 {delay:.0f} 秒")
            sleep_fn(delay)
            log("定时触发，开始归档流程")
            run_once_fn()
        except Exception as exc:
            log(f"告警：调度循环异常（进程继续）：{exc}\n{traceback.format_exc()}")
            try:
                sleep_fn(error_backoff_seconds)
            except Exception:
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="审计归档定时任务守护（周日 02:00）")
    parser.add_argument("--once", action="store_true", help="立即执行一次归档流程后退出")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="透传给 archive_audit.py：显式 dry-run，不写库",
    )
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS, help="归档多少天前的记录")
    parser.add_argument("--backup-dir", type=Path, default=DEFAULT_BACKUP_DIR, help="备份目录")
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG, help="追加日志路径")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    load_dotenv()  # WMI 进程不继承交互式会话环境；DB_* 由 .env 注入后再启动子进程

    def log(message: str) -> None:
        try:
            append_log(message, args.log)
        except Exception:
            print(message, flush=True)

    if args.once:
        ok = run_archive_once(
            days=args.days,
            dry_run=args.dry_run,
            backup_dir=args.backup_dir,
            log_path=args.log,
            log_fn=log,
        )
        return 0 if ok else 1

    log("watchdog 启动（调度时间：每周日 02:00，本地时间）")
    run_loop(
        days=args.days,
        dry_run=args.dry_run,
        backup_dir=args.backup_dir,
        log_path=args.log,
        log_fn=log,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
