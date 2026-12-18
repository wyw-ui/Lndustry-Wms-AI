"""数字孪生接入适配层测试：验证标准接口、仿真标注与真实/仿真来源判定。"""
from types import SimpleNamespace

from app.twin.adapters import (
    HttpAgvAdapter,
    OpcUaSignalAdapter,
    SampleVisionAdapter,
    SimulatedAgvAdapter,
)
from app.tools.wms_backend_tools import wms_base_var, wms_token_var


def test_simulated_agv_adapter_assign_status_cancel_with_simulation_label():
    agv = SimulatedAgvAdapter()
    assigned = agv.assign("AGV-1", "1-2-4-1", "TASK-1")
    assert assigned["ok"] is True
    assert assigned["source"] == "simulation"
    assert "未向真实 AGV 下发" in assigned["note"]
    status = agv.status()
    assert status["source"] == "simulation"
    assert status["count"] == 1
    cancelled = agv.cancel("TASK-1")
    assert cancelled["ok"] is True
    assert agv.status()["agvs"][0]["state"] == "待命"


def test_http_agv_adapter_requires_base_url():
    try:
        HttpAgvAdapter(base_url="")
    except ValueError:
        return
    raise AssertionError("真实 AGV 适配器缺少 base_url 时应拒绝初始化")


def test_opcua_adapter_marks_unconnected_when_backend_unavailable(monkeypatch):
    wms_base_var.set("http://127.0.0.1:1")
    wms_token_var.set("")
    adapter = OpcUaSignalAdapter()
    result = adapter.read_status()
    assert result["ok"] is True
    assert result["source"] == "unconnected"
    assert "未接" in result["note"]


def test_sample_vision_adapter_rejects_unknown_scene():
    adapter = SampleVisionAdapter()
    result = adapter.recognize("x.png", "unknown_scene")
    assert result["ok"] is False
    assert "未知视觉场景" in result["error"]


def test_sample_vision_adapter_marks_sample_source():
    adapter = SampleVisionAdapter()
    result = adapter.recognize("nonexistent.png", "picking")
    assert result["ok"] is True
    assert result["source"] == "sample"
    assert "非现场摄像头" in result["note"]
    assert "scene_fields" in result
