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


_AUTO_NODE_HINTS = ("state", "status", "运行", "状态", "speed", "速度", "load", "负载", "temperature", "温度")
_AUTO_MAX_NODES = 40


def _browse_children(
    node_id: str, connection_id: str
) -> tuple[list[dict[str, Any]], str | None]:
    body: dict[str, Any] = {"nodeId": node_id}
    if connection_id:
        body["connectionId"] = connection_id
    result = _post("/api/opcUa/browse", body)
    if not result.get("ok"):
        return [], str(result.get("error") or "OPC UA 浏览失败")
    return result.get("data") or [], None


def _discover_device_nodes(
    node_id: str, connection_id: str
) -> tuple[list[str], list[str]]:
    """从 Objects 根下钻，自动发现设备状态类变量节点；只读浏览，不写任何节点。

    浏览失败不再静默吞掉：返回错误列表供上层披露，避免 connected=True/0 节点
    被误读成「地址空间为空」。
    """
    found: list[str] = []
    seen: set[str] = set()
    browse_errors: list[str] = []

    def walk(current: str, depth: int) -> None:
        if depth > 3 or len(found) >= _AUTO_MAX_NODES:
            return
        rows, error = _browse_children(current, connection_id)
        if error:
            browse_errors.append(f"{current}: {error}")
            return
        for row in rows:
            child_id = str(row.get("nodeId") or "")
            if not child_id or child_id in seen:
                continue
            seen.add(child_id)
            name = str(row.get("browseName") or row.get("displayName") or "")
            node_class = str(row.get("nodeClass") or "").lower()
            if "variable" in node_class:
                if any(hint in name.lower() for hint in _AUTO_NODE_HINTS):
                    found.append(child_id)
            elif "object" in node_class and name.lower() not in {"server", "aliases", "types", "views"}:
                walk(child_id, depth + 1)

    walk(node_id or "i=85", 0)
    return found[:_AUTO_MAX_NODES], browse_errors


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
        if not connected:
            return ToolResult(
                ok=True,
                tool="opcua_device_status",
                data=status,
                count=1,
                meta={
                    "source": "Admin.NET OPC UA 服务 /api/opcUa/testConnection",
                    "connected": False,
                    "requires_confirmation": False,
                    "disclaimer": (
                        "后台未配置可用 OPC UA 服务器或服务器未启动，未读取到任何设备实时数据；"
                        "如需设备状态，请先在后台『OPC UA 配置』接入真实设备或仿真服务器"
                    ),
                    **algorithm_meta(),
                },
            ).model_dump()

        # 已连通但未指定节点：自动浏览地址空间并读取设备状态类节点，避免只回答“连接正常”。
        discovered, browse_errors = _discover_device_nodes("i=85", connection_id)
        body: dict[str, Any] = {"nodeIds": discovered}
        if connection_id:
            body["connectionId"] = connection_id
        read_result = _post("/api/opcUa/read", body)
        if not read_result.get("ok"):
            return ToolResult(ok=False, tool="opcua_device_status", error=read_result["error"]).model_dump()
        rows = read_result["data"] or []
        good = sum(1 for row in rows if row.get("isGood"))
        return ToolResult(
            ok=True,
            tool="opcua_device_status",
            data=rows,
            count=len(rows),
            meta={
                "source": "Admin.NET OPC UA 服务 /api/opcUa/browse + /api/opcUa/read（自动发现设备节点）",
                "connected": True,
                "auto_discovered_nodes": discovered,
                "readable_nodes": good,
                "browse_errors": browse_errors,
                "warnings": (
                    [f"地址空间浏览失败 {len(browse_errors)} 处，未发现节点不代表设备无状态变量"]
                    if browse_errors else []
                ),
                "requires_confirmation": False,
                "disclaimer": (
                    "数值来自 OPC UA 服务器真实节点读数；节点由地址空间自动发现，"
                    "现场接入时需按实际设备节点标定后再用于决策"
                    + ("；存在浏览失败，结果不完整，不得据此断言无可用设备节点" if browse_errors else "")
                ),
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
            side_effect_free=True,
            name="opcua_device_status",
            description=(
                "读取设备实时状态（只读）。复用后台已有 OPC UA 服务，不自带协议实现。"
                "用户问『堆垛机现在什么状态』『设备实时数据』『AGV/输送线当前读数』时使用。"
                "传入 nodeIds 按设备节点读取实时值；不传则先探测连接，连通后自动浏览地址空间"
                "读取设备状态/速度/负载/温度节点，不要只回答‘连接正常’。"
                "后台未接设备时如实返回未连接，绝不编造设备数据。"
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
            side_effect_free=True,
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
