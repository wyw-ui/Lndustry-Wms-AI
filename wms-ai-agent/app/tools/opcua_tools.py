"""OPC UA 设备实时数据工具（复用 Admin.NET 现有 OPC UA 服务，不新增协议实现）。

设计边界：
1. 只调用后台已有的 /api/opcUa/* 接口，不自己实现 OPC UA 协议栈。
2. 只读：只暴露 read / testConnection / browse，不暴露 write。
3. 后台未配置真实 OPC UA 服务器时，接口返回 connected=false，工具如实透传，绝不编造设备数据。
4. 供 AI 问答与预测性维护工具取设备实时状态；数据来自设备节点，需现场标定节点 Id。
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from ..algorithms.params import algorithm_meta
from ..domain.models import ToolResult
from .registry import ToolDefinition, ToolRegistry
from .wms_backend_tools import wms_base_var, wms_token_var


def _post(path: str, body: dict[str, Any]) -> dict[str, Any]:
    base = wms_base_var.get().rstrip("/")
    token = wms_token_var.get().strip()
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"{base}{path}",
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        return {"ok": False, "error": f"后台接口 HTTP {exc.code}: {detail}"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"后台接口调用失败: {exc}"}
    if str(payload.get("code")) != "200":
        return {"ok": False, "error": f"后台业务错误: {payload.get('message') or payload.get('code')}"}
    return {"ok": True, "data": payload.get("result")}


def register_opcua_tools(registry: ToolRegistry) -> ToolRegistry:
    def opcua_device_status(node_ids: list[str] | None = None, connection_id: str = "") -> dict[str, Any]:
        """读取设备实时节点状态；不配置节点时先做连接探测，如实返回是否连通。"""
        if node_ids:
            body: dict[str, Any] = {"nodeIds": node_ids[:200]}
            if connection_id:
                body["connectionId"] = connection_id
            result = _post("/api/opcUa/read", body)
            if not result.get("ok"):
                return ToolResult(ok=False, tool="opcua_device_status", error=result["error"]).model_dump()
            rows = result["data"] or []
            good = sum(1 for row in rows if row.get("isGood"))
            return ToolResult(
                ok=True,
                tool="opcua_device_status",
                data=rows,
                count=len(rows),
                meta={
                    "source": "Admin.NET OPC UA 服务 /api/opcUa/read（设备实时节点）",
                    "readable_nodes": good,
                    "total_nodes": len(rows),
                    "node_ids": node_ids[:200],
                    "requires_confirmation": False,
                    "disclaimer": "节点值来自设备实时读数；节点 Id 需现场按设备地址空间标定，未标定的节点不可用于决策",
                    **algorithm_meta(),
                },
            ).model_dump()

        # 未给节点：只探测连接，不编造任何设备状态
        result = _post("/api/opcUa/testConnection", {"id": connection_id} if connection_id else {})
        if not result.get("ok"):
            return ToolResult(ok=False, tool="opcua_device_status", error=result["error"]).model_dump()
        status = result["data"] or {}
        connected = bool(status.get("connected"))
        return ToolResult(
            ok=True,
            tool="opcua_device_status",
            data=status,
            count=1,
            meta={
                "source": "Admin.NET OPC UA 服务 /api/opcUa/testConnection",
                "connected": connected,
                "requires_confirmation": False,
                "disclaimer": (
                    "后台未配置可用 OPC UA 服务器或服务器未启动，未读取到任何设备实时数据；"
                    "如需设备状态，请先在后台『OPC UA 配置』接入真实设备或仿真服务器，并提供节点 Id"
                ) if not connected else "连接正常；读取具体状态请提供设备节点 Id",
                **algorithm_meta(),
            },
        ).model_dump()

    def opcua_browse_nodes(node_id: str = "i=85", connection_id: str = "") -> dict[str, Any]:
        """浏览 OPC UA 地址空间一层子节点，用于发现设备节点 Id（只读）。"""
        body: dict[str, Any] = {"nodeId": node_id or "i=85"}
        if connection_id:
            body["connectionId"] = connection_id
        result = _post("/api/opcUa/browse", body)
        if not result.get("ok"):
            return ToolResult(ok=False, tool="opcua_browse_nodes", error=result["error"]).model_dump()
        rows = result["data"] or []
        return ToolResult(
            ok=True,
            tool="opcua_browse_nodes",
            data=rows,
            count=len(rows),
            meta={
                "source": "Admin.NET OPC UA 服务 /api/opcUa/browse（只读地址空间浏览）",
                "node_id": node_id,
                "requires_confirmation": False,
                **algorithm_meta(),
            },
        ).model_dump()

    registry.register(
        ToolDefinition(
            name="opcua_device_status",
            description=(
                "读取设备实时状态（只读）。复用后台已有 OPC UA 服务，不自带协议实现。"
                "用户问『堆垛机现在什么状态』『设备实时数据』『AGV/输送线当前读数』时使用。"
                "传入 nodeIds 按设备节点读取实时值；不传则先探测 OPC UA 服务器是否连通。"
                "后台未接真实设备时如实返回未连接，绝不编造设备数据。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "node_ids": {"type": "array", "items": {"type": "string"},
                                 "description": "设备节点 Id 列表，如 ['ns=2;s=Stacker1.State']；最多200个；不传则只探测连接"},
                    "connection_id": {"type": "string", "description": "OPC UA 连接 Id；空=默认连接"},
                },
                "required": [],
            },
            read_only=True,
        ),
        opcua_device_status,
    )
    registry.register(
        ToolDefinition(
            name="opcua_browse_nodes",
            description=(
                "浏览 OPC UA 设备地址空间（只读），用于 discovering 设备节点 Id。"
                "用户问『有哪些设备节点』『OPC UA 地址空间』或需要先找节点 Id 再读状态时使用。"
                "默认从 Objects 根 i=85 开始逐层下钻。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "node_id": {"type": "string", "description": "起始节点 Id；默认 i=85（Objects 根）"},
                    "connection_id": {"type": "string", "description": "OPC UA 连接 Id；空=默认连接"},
                },
                "required": [],
            },
            read_only=True,
        ),
        opcua_browse_nodes,
    )
    return registry
