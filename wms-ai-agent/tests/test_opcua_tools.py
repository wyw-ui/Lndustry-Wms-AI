"""OPC UA 工具测试：验证透传真实接口数据、未连接时不编造、只读边界。"""
import asyncio
from app.tools.opcua_tools import register_opcua_tools
from app.tools.registry import ToolRegistry


def _registry() -> ToolRegistry:
    return ToolRegistry()


def test_opcua_tools_are_registered_readonly():
    registry = register_opcua_tools(_registry())
    names = registry.names()
    assert "opcua_device_status" in names
    assert "opcua_browse_nodes" in names
    assert "opcua_write" not in names  # 不暴露写能力
    assert registry.get("opcua_device_status").read_only is True


def test_device_status_reports_disconnected_without_fabricating(monkeypatch):
    import app.tools.opcua_tools as mod

    calls: list[tuple[str, dict]] = []

    def fake_post(path: str, body: dict):
        calls.append((path, body))
        return {
            "ok": True,
            "data": {"connected": False, "message": "目标计算机积极拒绝", "endpointUrl": "opc.tcp://localhost:53530"},
        }

    monkeypatch.setattr(mod, "_post", fake_post)
    registry = register_opcua_tools(_registry())
    result = asyncio.run(registry.call("opcua_device_status", {}))  # type: ignore

    assert result["ok"] is True
    assert result["data"]["connected"] is False
    assert "绝不编造" in result["meta"]["disclaimer"] or "未读取到任何设备实时数据" in result["meta"]["disclaimer"]
    assert calls[0][0] == "/api/opcUa/testConnection"


def test_device_status_reads_nodes_when_provided(monkeypatch):
    import app.tools.opcua_tools as mod

    captured: dict = {}

    def fake_post(path: str, body: dict):
        captured["path"] = path
        captured["body"] = body
        return {
            "ok": True,
            "data": [
                {"nodeId": "ns=2;s=Stacker1.State", "value": "RUNNING", "isGood": True},
                {"nodeId": "ns=2;s=Stacker2.State", "value": "", "isGood": False},
            ],
        }

    monkeypatch.setattr(mod, "_post", fake_post)
    registry = register_opcua_tools(_registry())
    result = asyncio.run(registry.call("opcua_device_status", {"node_ids": ["ns=2;s=Stacker1.State", "ns=2;s=Stacker2.State"]}))  # type: ignore

    assert captured["path"] == "/api/opcUa/read"
    assert result["ok"] is True
    assert result["count"] == 2
    assert result["meta"]["readable_nodes"] == 1
    assert result["data"][0]["value"] == "RUNNING"  # 逐字来自接口


def test_device_status_auto_discovers_nodes_when_connected(monkeypatch):
    import app.tools.opcua_tools as mod

    calls: list[str] = []

    def fake_post(path: str, body: dict):
        calls.append(path)
        if path == "/api/opcUa/testConnection":
            return {"ok": True, "data": {"connected": True}}
        if path == "/api/opcUa/browse":
            node = body["nodeId"]
            if node == "i=85":
                return {"ok": True, "data": [{"nodeId": "ns=2;s=WMS", "browseName": "WMS", "nodeClass": "Object"}]}
            if node == "ns=2;s=WMS":
                return {"ok": True, "data": [{"nodeId": "ns=2;s=Stacker01", "browseName": "Stacker01", "nodeClass": "Object"}]}
            return {"ok": True, "data": [{"nodeId": "ns=2;s=Stacker01.State", "browseName": "State", "nodeClass": "Variable"}]}
        if path == "/api/opcUa/read":
            assert body["nodeIds"] == ["ns=2;s=Stacker01.State"]
            return {"ok": True, "data": [{"nodeId": "ns=2;s=Stacker01.State", "value": "1", "isGood": True}]}
        return {"ok": False, "error": "unexpected path"}

    monkeypatch.setattr(mod, "_post", fake_post)
    registry = register_opcua_tools(_registry())
    result = asyncio.run(registry.call("opcua_device_status", {}))  # type: ignore

    assert result["ok"] is True
    assert result["data"][0]["value"] == "1"
    assert result["meta"]["auto_discovered_nodes"] == ["ns=2;s=Stacker01.State"]
    assert "/api/opcUa/read" in calls


def test_browse_nodes_passthrough(monkeypatch):
    import app.tools.opcua_tools as mod

    def fake_post(path: str, body: dict):
        assert path == "/api/opcUa/browse"
        return {"ok": True, "data": [{"nodeId": "i=85", "displayName": "Objects", "nodeClass": "Object"}]}

    monkeypatch.setattr(mod, "_post", fake_post)
    registry = register_opcua_tools(_registry())
    result = asyncio.run(registry.call("opcua_browse_nodes", {"node_id": "i=85"}))  # type: ignore
    assert result["ok"] is True
    assert result["data"][0]["displayName"] == "Objects"


def test_upstream_error_is_surfaced(monkeypatch):
    import app.tools.opcua_tools as mod

    monkeypatch.setattr(mod, "_post", lambda path, body: {"ok": False, "error": "后台接口 HTTP 500"})
    registry = register_opcua_tools(_registry())
    result = asyncio.run(registry.call("opcua_device_status", {}))  # type: ignore
    assert result["ok"] is False
    assert "HTTP 500" in result["error"]
