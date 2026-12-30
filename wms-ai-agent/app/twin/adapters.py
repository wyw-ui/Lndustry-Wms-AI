"""数字孪生硬件接入适配层：标准命令接口 + simulator 适配器。

设计目的（用户原话）："就算没有硬件也要做出来，在数字孪生平台上做成模型用来测试，
这样真正接入的时候会好做。" 因此这里定义稳定的接口契约，默认实现是仿真适配器，
真实硬件到位时只需替换 adapter，不改上层孪生页与调用方。

三类适配器：
1. AgvDispatchAdapter —— AGV 调度命令（assign/move/status/cancel）
2. DeviceSignalAdapter —— 设备实时信号（复用 OPC UA 只读通道，标注真实/仿真）
3. VisionAdapter —— 视觉识别（image→识别结果，样例验证，标注非现场摄像头）

边界：所有默认适配器都在返回里写 source=simulation / sample，绝不冒充真实硬件。
不写任何 WMS 业务表，不发真实硬件控制命令（send_command 在 simulator 下只回显不执行）。
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from typing import Any

from ..tools.wms_backend_tools import wms_base_var, wms_token_var


# ---------------------------------------------------------------------------
# 1. AGV 调度适配层
# ---------------------------------------------------------------------------
class AgvDispatchAdapter(ABC):
    """AGV 调度标准接口。真实 AGV 厂商实现此接口即可替换 simulator。"""

    kind = "base"

    @abstractmethod
    def assign(self, agv_id: str, target: str, task_no: str) -> dict[str, Any]:
        ...

    @abstractmethod
    def status(self, agv_id: str = "") -> dict[str, Any]:
        ...

    @abstractmethod
    def cancel(self, task_no: str) -> dict[str, Any]:
        ...

    def complete(self, task_no: str) -> dict[str, Any]:
        """任务正常完成；默认无操作，仿真适配器覆盖为状态迁移。"""
        return {"ok": False, "error": "该适配器不支持 complete 命令"}


class SimulatedAgvAdapter(AgvDispatchAdapter):
    """仿真 AGV 适配器：只登记命令与回显状态，不接任何硬件。"""

    kind = "simulation"
    MAX_TRACKED = 1000
    # 仿真任务老化时间：超时仍未 complete/cancel 的任务自动淘汰，避免长期占用 AGV。
    TASK_TTL_SECONDS = 3600

    def __init__(self) -> None:
        self._tasks: dict[str, dict[str, Any]] = {}
        self._agvs: dict[str, dict[str, Any]] = {}

    def _purge_expired(self) -> None:
        now = time.time()
        expired = [
            task_no
            for task_no, record in self._tasks.items()
            if record.get("status") == "assigned"
            and now - float(record.get("assigned_at", 0)) > self.TASK_TTL_SECONDS
        ]
        for task_no in expired:
            self.cancel(task_no)

    def assign(self, agv_id: str, target: str, task_no: str) -> dict[str, Any]:
        self._purge_expired()
        task_full = task_no not in self._tasks and len(self._tasks) >= self.MAX_TRACKED
        agv_full = agv_id not in self._agvs and len(self._agvs) >= self.MAX_TRACKED
        if task_full or agv_full:
            return {
                "ok": False,
                "source": self.kind,
                "error": f"仿真任务/AGV 已达上限 {self.MAX_TRACKED}，请先取消旧任务",
            }
        record = {
            "task_no": task_no,
            "agv_id": agv_id,
            "target": target,
            "status": "assigned",
            "assigned_at": round(time.time(), 3),
        }
        self._tasks[task_no] = record
        self._agvs[agv_id] = {"agv_id": agv_id, "state": "前往目标", "task_no": task_no, "target": target}
        return {"ok": True, "source": self.kind, "command": "assign", **record,
                "note": "仿真调度，未向真实 AGV 下发任何命令"}

    def status(self, agv_id: str = "") -> dict[str, Any]:
        self._purge_expired()
        rows = [dict(v) for k, v in self._agvs.items() if not agv_id or k == agv_id]
        return {"ok": True, "source": self.kind, "agvs": rows, "count": len(rows),
                "note": "仿真 AGV 状态，非真实遥测"}

    def complete(self, task_no: str) -> dict[str, Any]:
        task = self._tasks.get(task_no)
        if not task:
            return {"ok": False, "source": self.kind, "error": "仿真任务不存在或已结束"}
        task["status"] = "completed"
        for agv in self._agvs.values():
            if agv.get("task_no") == task_no:
                agv.update(state="待命", task_no="", target="")
        self._tasks.pop(task_no, None)
        return {"ok": True, "source": self.kind, "command": "complete", "task_no": task_no,
                "note": "仅结束仿真任务，未向真实 AGV 下发命令"}

    def cancel(self, task_no: str) -> dict[str, Any]:
        task = self._tasks.pop(task_no, None)
        if not task:
            return {"ok": False, "source": self.kind, "error": "仿真任务不存在或已结束"}
        for agv in self._agvs.values():
            if agv.get("task_no") == task_no:
                agv.update(state="待命", task_no="", target="")
        return {"ok": True, "source": self.kind, "command": "cancel", "task_no": task_no,
                "note": "仅取消仿真任务，未向真实 AGV 下发命令"}


class HttpAgvAdapter(AgvDispatchAdapter):
    """真实 AGV HTTP 协议适配器骨架：拿到厂商接口后填入 path 即可切换。

    默认不启用；仅当 base_url 与命令路径配置齐全时才发真实 HTTP 命令。
    """

    kind = "real_http"

    DEFAULT_PATHS = {
        "assign": "/agv/assign",
        "status": "/agv/status",
        "cancel": "/agv/cancel",
        "complete": "/agv/complete",
    }

    def __init__(self, base_url: str, paths: dict[str, str] | None = None, token: str = "") -> None:
        if not base_url:
            raise ValueError("真实 AGV 适配器需要 base_url")
        self.base_url = base_url.rstrip("/")
        # 路径可由 AGV_PATHS（JSON）覆盖，适配不同厂商协议，不改代码。
        self.paths = dict(self.DEFAULT_PATHS)
        if paths:
            self.paths.update({key: str(value) for key, value in paths.items() if str(value).startswith("/")})
        self.token = token
        self.timeout = max(1, int(os.environ.get("AGV_HTTP_TIMEOUT_SECONDS", "10")))
        self.max_retries = max(0, int(os.environ.get("AGV_HTTP_RETRIES", "1")))

    def _post(self, command: str, body: dict[str, Any]) -> dict[str, Any]:
        path = self.paths.get(command)
        if not path:
            return {"ok": False, "source": self.kind, "error": f"未配置 {command} 命令路径"}
        headers = {"Content-Type": "application/json", "X-Trace-Id": body.get("traceId", "")}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        payload: dict[str, Any] | None = None
        last_error: str = ""
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(
                f"{self.base_url}{path}",
                data=json.dumps(body).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                last_error = ""
                break
            except (urllib.error.URLError, ValueError, TimeoutError) as exc:
                last_error = f"AGV 接口调用失败: {exc}"
                if attempt < self.max_retries:
                    time.sleep(0.2 * (attempt + 1))
        if last_error or payload is None:
            return {"ok": False, "source": self.kind, "error": last_error or "AGV 接口无响应"}
        # 厂商返回 code!=200 时不得把失败当成功（真实设备必须严格判定）。
        code = payload.get("code") if isinstance(payload, dict) else None
        if code is not None and str(code) not in {"200", "0", "success"}:
            return {
                "ok": False, "source": self.kind, "command": command,
                "error": f"AGV 网关业务失败: code={code}, message={payload.get('message') or ''}",
                "data": payload,
            }
        return {"ok": True, "source": self.kind, "command": command, "data": payload}

    def assign(self, agv_id: str, target: str, task_no: str) -> dict[str, Any]:
        return self._post("assign", {"agvId": agv_id, "target": target, "taskNo": task_no})

    def status(self, agv_id: str = "") -> dict[str, Any]:
        return self._post("status", {"agvId": agv_id})

    def cancel(self, task_no: str) -> dict[str, Any]:
        return self._post("cancel", {"taskNo": task_no})

    def complete(self, task_no: str) -> dict[str, Any]:
        return self._post("complete", {"taskNo": task_no})

    def health(self) -> dict[str, Any]:
        """真实网关健康探测：只读取状态，不发调度命令。"""
        return self._post("status", {})


def build_agv_dispatch(mode: str, base_url: str = "", token: str = "") -> AgvDispatchAdapter:
    """按配置选择 AGV 适配器。

    启动期：mode=real_http 但 base_url 为空 → 直接抛错拒绝启动（不是回退）；
    运行期：网关不可达由 HttpAgvAdapter 返回 ok=false + error，调用方按需决定是否降级，
    绝不把仿真结果冒充真实硬件命令回执。
    """
    normalized = str(mode or "").strip().lower()
    if normalized == "real_http":
        if not base_url:
            raise ValueError("AGV_DISPATCH_MODE=real_http 必须配置 AGV_BASE_URL")
        import json as _json
        raw_paths = os.environ.get("AGV_PATHS", "").strip()
        paths: dict[str, str] = {}
        if raw_paths:
            try:
                parsed = _json.loads(raw_paths)
                if isinstance(parsed, dict):
                    paths = {str(k): str(v) for k, v in parsed.items()}
            except ValueError as exc:
                raise ValueError(f"AGV_PATHS 不是合法 JSON: {exc}") from exc
        return HttpAgvAdapter(base_url=base_url, paths=paths, token=token)
    return SimulatedAgvAdapter()


# ---------------------------------------------------------------------------
# 2. 设备信号适配层（复用现有 OPC UA 只读通道）
# ---------------------------------------------------------------------------
class DeviceSignalAdapter(ABC):
    """设备实时信号标准接口。真实/仿真由 OPC UA 后台地址决定。"""

    @abstractmethod
    def read_status(self, node_ids: list[str] | None = None) -> dict[str, Any]:
        ...


class OpcUaSignalAdapter(DeviceSignalAdapter):
    """复用 Admin.NET 后台 OPC UA 只读接口；数据来源由后台返回的连接决定。"""

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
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
            with urllib.request.urlopen(req, timeout=15) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": f"OPC UA 后台调用失败: {exc}"}
        if str(payload.get("code")) != "200":
            return {"ok": False, "error": f"后台业务错误: {payload.get('message') or payload.get('code')}"}
        return {"ok": True, "data": payload.get("result")}

    def read_status(self, node_ids: list[str] | None = None) -> dict[str, Any]:
        probe = self._post("/api/opcUa/testConnection", {})
        result = probe.get("data") or {}
        connected = bool(result.get("connected")) if isinstance(result, dict) else False
        # 端点字符串（含 localhost、端口、simulation 字样）一律不作为仿真判据：
        # 客户可能把真实 OPC UA 部署在 localhost，或用 simulation 作为业务命名。
        # 只信后台显式声明的 source / data_source。
        endpoint = str(result.get("endpoint") or result.get("serverUrl") or "") if isinstance(result, dict) else ""
        declared = str(result.get("source") or result.get("data_source") or "").strip().lower() if isinstance(result, dict) else ""
        is_sim = declared in {"simulation", "sim"}
        is_real = declared in {"real", "real_http", "opc_ua_real", "real_opc_ua"}
        # 第 57 轮 P1-J：未显式声明 source 时默认 unknown，绝不默认 real；
        # 未连接时 connected=false 且 source=unconnected。
        if not connected:
            source = "unconnected"
        elif is_sim:
            source = "simulation"
        elif is_real:
            source = "real"
        else:
            source = "unknown"
        payload: dict[str, Any] = {
            "ok": True,
            "source": source,
            "connected": connected,
            "endpoint": endpoint,
            "source_explicitly_declared": bool(declared),
            "note": {
                "unconnected": "后台未接 OPC UA 服务器，无设备实时信号（connected=false）",
                "simulation": "后台显式声明为仿真/本地 OPC UA 服务器，非真实设备信号",
                "real": "后台显式声明连接真实 OPC UA 服务器；节点语义仍需现场标定",
                "unknown": "后台已连接但未显式声明 source/data_source，按 unknown 处理，拒绝默认 real；须现场声明后重读",
            }[source],
        }
        if connected and node_ids:
            read = self._post("/api/opcUa/read", {"nodeIds": node_ids[:200]})
            payload["nodes"] = read.get("data") if read.get("ok") else []
            payload["read_ok"] = read.get("ok")
        return payload


# ---------------------------------------------------------------------------
# 3. 视觉识别适配层（样例验证，非现场摄像头）
# ---------------------------------------------------------------------------
class VisionAdapter(ABC):
    """视觉识别标准接口：图片 → 识别结果。真实摄像头到位只换实现。"""

    @abstractmethod
    def recognize(self, image_path: str, scene: str) -> dict[str, Any]:
        ...


class SampleVisionAdapter(VisionAdapter):
    """样例视觉适配器：用 OCR/规则对图片做链路验证，明确标注非现场摄像头。

    scene: picking（拣选）/ palletizing（码垛）/ inventory（盘点）
    当前只验证"图片→结构化结果→业务字段"链路能跑通，不承诺现场识别率。
    """

    VALID_SCENES = ("picking", "palletizing", "inventory")

    def recognize(self, image_path: str, scene: str) -> dict[str, Any]:
        if scene not in self.VALID_SCENES:
            return {"ok": False, "error": f"未知视觉场景: {scene}"}
        from ..ocr.engine import image_to_text, ocr_available

        base: dict[str, Any] = {
            "ok": True,
            "source": "sample",
            "scene": scene,
            "image_path": image_path,
            "confidence": None,
            "needs_review": True,
            "note": "样例验证：非现场摄像头，不代表真实场景识别准确率；结果必须人工复核",
        }
        if not ocr_available():
            base.update(
                recognized=False,
                reason="OCR 引擎不可用，未做识别；链路已验证到接口层",
                scene_fields=self._scene_fields(scene, {}),
            )
            return base
        extracted = image_to_text(image_path)
        base.update(
            recognized=bool(extracted.get("ok")),
            ocr=extracted,
            scene_fields=self._scene_fields(scene, extracted),
        )
        return base

    @staticmethod
    def _scene_fields(scene: str, extracted: dict[str, Any]) -> dict[str, Any]:
        text = str(extracted.get("text") or "")
        fields: dict[str, Any] = {"raw_text_length": len(text)}
        if scene == "picking":
            # 拣选场景关注库位码/物料码/数量；用简单规则抽取，样例口径
            import re

            fields["location_codes"] = re.findall(r"\b\d-\d-\d-\d\b", text)[:10]
            fields["quantity_tokens"] = re.findall(r"\b\d{1,4}\b", text)[:10]
        elif scene == "palletizing":
            fields["layer_keywords"] = [w for w in ("层", "托", "码垛", "料箱") if w in text]
        else:
            fields["count_keywords"] = [w for w in ("盘点", "实盘", "数量", "差异") if w in text]
        return fields
