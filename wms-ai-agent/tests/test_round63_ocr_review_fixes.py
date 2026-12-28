"""第 63 轮：OCR 委托模式审查 4 项 Bug 的回归门禁。"""
from __future__ import annotations

import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
WEB = REPO / "Web"


def test_simulation_run_route_bound_to_handler():
    """OCR-1：/simulation/run 必须绑定 simulation_run，不能误绑私有 helper 导致 422。"""
    from fastapi.testclient import TestClient
    from app.main import app

    routes = [r for r in app.routes if getattr(r, "path", "") == "/simulation/run"]
    assert len(routes) == 1
    route = routes[0]
    assert route.endpoint.__name__ == "simulation_run"
    assert "POST" in (getattr(route, "methods", None) or set())
    assert all(p.name != "scenario" for p in route.dependant.query_params)
    resp = TestClient(app).post("/simulation/run", json={"wave_strategy": "AUTO"})
    assert resp.status_code != 422
    assert resp.status_code in (200, 503)


def test_frontend_gate_cleanup_fail_closed():
    """OCR-2：前端门禁 cleanup 异常不能使 CI 以 exitCode=0 误放行。"""
    text = (WEB / "scripts" / "frontend-gate.mjs").read_text(encoding="utf-8")
    assert "[frontend-gate] FAIL_CLOSED_CLEANUP:" in text
    assert "[frontend-gate] FAIL_CLOSED_UNHANDLED:" in text
    assert "} finally {\n  try {\n    cleanup();" in text
    assert ".catch((err) => {\n  exitCode = 1;" in text
    # 行为验证：等价结构在 finally 抛错时必须以非 0 退出
    snippet = (
        "let exitCode = 0; (async () => { try {} finally { throw new Error('cleanup failed'); } })()"
        ".catch((err) => { exitCode = 1; console.error(err.message); })"
        ".finally(() => process.exit(exitCode));"
    )
    proc = subprocess.run(["node", "-e", snippet], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 1


def test_freshness_covers_core_runtime_entry(tmp_path: Path):
    """OCR-3：M-2 关键清单必须覆盖 FastAPI 主入口与核心运行时，并检出主入口过期。"""
    from scripts.check_deployment_freshness import CRITICAL_RELATIVE_PATHS, ZIP_PREFIX, check

    required = (
        "wms-ai-agent/app/main.py",
        "wms-ai-agent/app/audit/executor.py",
        "wms-ai-agent/app/audit/state.py",
        "wms-ai-agent/app/algorithms/intelligence.py",
        "wms-ai-agent/app/algorithms/params.py",
        "wms-ai-agent/app/simulation/engine.py",
        "wms-ai-agent/config/auth_scope.yaml",
        "wms-ai-agent/config/execution.yaml",
    )
    assert set(required) <= set(CRITICAL_RELATIVE_PATHS)
    assert len(CRITICAL_RELATIVE_PATHS) >= 40
    live = check()
    assert live["checked_files"] == len(CRITICAL_RELATIVE_PATHS)
    if not live["ok"]:
        # 本轮按要求不重打包：核心入口 app/main.py 过期必须被检出并阻断 M-2
        assert "wms-ai-agent/app/main.py" in {x["path"] for x in live["stale_files"] + live["missing_in_package"]}

    # 构造仅 app/main.py 过期的一键包，验证核心入口被纳入后门禁能阻断
    stale_zip = tmp_path / "stale-main.zip"
    with zipfile.ZipFile(stale_zip, "w") as zf:
        zf.writestr(
            ZIP_PREFIX + "wms-ai-agent/app/main.py",
            (REPO / "wms-ai-agent/app/main.py").read_bytes() + b"\n# stale entry\n",
        )
    stale = check(stale_zip, critical_paths=["wms-ai-agent/app/main.py"])
    assert stale["ok"] is False
    assert [x["path"] for x in stale["stale_files"]] == ["wms-ai-agent/app/main.py"]


def test_freshness_manifest_has_no_deleted_source_files():
    """文档清理后关键清单不得残留已删除源文件，避免虚假 source_missing。"""
    from scripts.check_deployment_freshness import CRITICAL_RELATIVE_PATHS

    missing = [rel for rel in CRITICAL_RELATIVE_PATHS if not (REPO / rel).is_file()]
    assert missing == []


def test_decision_guard_no_redundant_data_quality_fallback():
    """OCR-4：suggest_reslot 的 data_quality 二次回退与首次读取等价，已删除。"""
    text = (WEB / "src" / "utils" / "decisionGuard.ts").read_text(encoding="utf-8")
    assert "'data_quality' in data" not in text
    assert "const dq = data && typeof data === 'object'" in text
