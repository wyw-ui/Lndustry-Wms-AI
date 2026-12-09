"""归档 watchdog 纯逻辑测试：不真连库、不真 sleep、不真启动常驻进程。"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from scripts import archive_watchdog as wd


def _touch(path: Path, now: datetime, age_hours: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('-- backup --', encoding='utf-8')
    stamp = (now - timedelta(hours=age_hours)).timestamp()
    os.utime(path, (stamp, stamp))


def test_next_sunday_2am_cross_day_week_and_year():
    cases = [
        (datetime(2026, 12, 9, 10, 0), datetime(2026, 12, 13, 2, 0)),
        (datetime(2026, 12, 13, 1, 59, 59), datetime(2026, 12, 13, 2, 0)),
        (datetime(2026, 12, 13, 2, 0, 0), datetime(2026, 12, 20, 2, 0)),
        (datetime(2026, 12, 12, 23, 59, 59), datetime(2026, 12, 13, 2, 0)),
        (datetime(2026, 12, 31, 9, 0), datetime(2027, 1, 3, 2, 0)),
    ]
    for now, expected in cases:
        assert wd.next_sunday_2am(now) == expected, now


def test_backup_check_valid_missing_expired(tmp_path: Path):
    now = datetime(2026, 12, 8, 12, 0, 0)
    directory = tmp_path / 'backups'
    directory.mkdir()

    ok, detail = wd.check_backup(directory, now=now)
    assert not ok and '缺失' in detail

    ok, detail = wd.check_backup(tmp_path / 'none', now=now)
    assert not ok and '不存在' in detail

    _touch(directory / 'wms_ai_audit-20261208.sql', now, 1.0)
    _touch(directory / 'unrelated.sql', now, 100.0)
    ok, detail = wd.check_backup(directory, now=now)
    assert ok and '有效' in detail

    stale_dir = tmp_path / 'stale-backups'
    _touch(stale_dir / 'wms_ai_audit-20261207.sql', now, 25.0)
    ok, detail = wd.check_backup(stale_dir, now=now)
    assert not ok and '过期' in detail


def test_once_and_dry_run_argument_parsing():
    args = wd.build_parser().parse_args(['--once', '--dry-run', '--days', '30'])
    assert args.once is True and args.dry_run is True and args.days == 30
    default = wd.build_parser().parse_args([])
    assert default.once is False and default.dry_run is False

    apply_cmd = wd.build_archive_command(90, python_exe='python')
    assert apply_cmd == [
        'python', str(wd.ROOT / 'scripts' / 'archive_audit.py'),
        '--apply', '--days', '90',
    ]
    dry_cmd = wd.build_archive_command(90, dry_run=True, python_exe='python')
    assert '--dry-run' in dry_cmd and '--apply' not in dry_cmd


def test_backup_gate_skips_run_and_dry_run_transmission(tmp_path: Path):
    backup_dir = tmp_path / 'backups'
    backup_dir.mkdir()
    logs: list[str] = []
    runs: list[list[str]] = []

    def fake_runner(command: list[str], **kwargs):
        runs.append(command)
        return SimpleNamespace(stdout='ok', stderr='', returncode=0)

    common = dict(
        backup_dir=backup_dir,
        log_path=tmp_path / 'watch.log',
        log_fn=logs.append,
        runner=fake_runner,
        python_exe='python',
    )
    assert wd.run_archive_once(**common) is False
    assert runs == [] and any('跳过归档' in line for line in logs)

    _touch(backup_dir / 'wms_ai_audit-20261208.sql', datetime.now(), 1.0)
    assert wd.run_archive_once(**common) is True
    assert '--apply' in runs[-1]
    assert wd.run_archive_once(dry_run=True, **common) is True
    assert '--dry-run' in runs[-1] and '--apply' not in runs[-1]


def test_loop_continues_after_exception():
    sleeps: list[float] = []
    logs: list[str] = []
    calls: list[int] = []

    def flaky_once() -> bool:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError('模拟异常')
        return True

    wd.run_loop(
        max_iterations=3,
        log_fn=logs.append,
        sleep_fn=sleeps.append,
        run_once_fn=flaky_once,
    )
    assert len(calls) == 3
    assert any('异常' in line and '模拟异常' in line for line in logs)
    # 3 次定时等待 + 1 次异常退避
    assert len(sleeps) == 4 and 60.0 in sleeps


def test_main_once_calls_run_archive_once(monkeypatch, tmp_path: Path):
    called: dict = {}
    monkeypatch.setattr(wd, 'load_dotenv', lambda: {})
    monkeypatch.setattr(
        wd,
        'run_archive_once',
        lambda **kwargs: called.update(kwargs) or True,
    )
    code = wd.main(['--once', '--dry-run', '--log', str(tmp_path / 'w.log')])
    assert code == 0 and called['dry_run'] is True
