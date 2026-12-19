""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .adapters.sql_adapter import SqlAdapter, query_scope_var
from .algorithms.params import algorithm_meta, load_algorithm_params
from .agent.llm_client import create_llm_client
from .agent.ollama_client import message_content
from .agent.orchestrator import Orchestrator
from .agent import form_filler
from .audit.config import StartupConfigError, load_audit_schema, load_execution_config
from .audit.executor import build_executor
from .audit.identity import identity_hash as _suggestion_identity_hash
from .audit.state import AuditConflict, AuditNotFound
from .audit.staleness import StalenessSweeper, SweepConfig
from .audit.store import AuditStore
from .analytics.baseline import BaselineStore
from .analytics.roi import compute_roi
from .ocr.engine import ocr_available, reconcile_documents
from .config import get_settings, load_adapter
from .simulation.api_models import SimulationCompareRequest, SimulationRunRequest
from .simulation.history import SimulationHistory
from .simulation.mapf import plan_mapf
from .simulation.jobasrp import solve_jobasrp
from .twin.adapters import SimulatedAgvAdapter, OpcUaSignalAdapter, SampleVisionAdapter
from .simulation.engine import (
    ROUTING_STRATEGIES,
    WAVE_STRATEGIES,
    compare_scenarios,
    run_simulation,
)
from .tools.algorithm_tools import register_algorithm_tools
from .tools import entity_tools
from .tools.entity_tools import register_entity_tools
from .tools.intelligence_tools import register_intelligence_tools
from .tools.inventory_tools import build_inventory_tools
from .tools.opcua_tools import register_opcua_tools
from .tools.registry import WRITE_TOOL_STUBS
from .tools import wms_backend_tools


SUGGESTION_TOOLS = {
    "suggest_waves",
    "suggest_locations",
    "suggest_reslot",
    "forecast_demand",
    "predict_stockout",
    "suggest_replenishment",
    "suggest_transfer",
    "forecast_labor",
    "detect_anomalies",
    "predict_fulfillment_risk",
    "predict_maintenance",
    "suggest_pick_path",
    "wms_recommend_putaway",
    "wms_recommend_pick",
}

logger = logging.getLogger(__name__)

CHAT_SESSION_TTL_SECONDS = 30 * 60
MAX_CHAT_SESSIONS = 200
MAX_REQUEST_BODY_BYTES = 10 * 1024


async def _suggestion_sweep_loop(sweeper: StalenessSweeper) -> None:
    ""
    while True:
        try:
            await asyncio.sleep(sweeper.config.interval_seconds)
            result = await asyncio.to_thread(sweeper.sweep_once)
            if result.get("stale"):
                logger.info(
                    "建议时效巡检：检查 %s 条，失效 %s 条，已拒绝 %s 条",
                    result.get("checked"), result.get("stale"), result.get("rejected"),
                )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("建议时效巡检循环异常：%s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    app.state.health_cache = _get_health_cache()
    adapter_config = load_adapter()
    adapter = SqlAdapter(adapter_config)
    registry = register_intelligence_tools(
        register_algorithm_tools(build_inventory_tools(adapter), adapter), adapter
    )

    registry = register_entity_tools(registry, adapter.connection_kwargs)

    registry = wms_backend_tools.register_wms_backend_tools(registry)
    registry = register_opcua_tools(registry)


    client = create_llm_client(settings)
    app.state.settings = settings
    app.state.adapter = adapter
    app.state.simulation_history = SimulationHistory()
    try:
        baseline_store = BaselineStore()
        baseline_store.initialize()
        app.state.baseline_store = baseline_store
    except Exception as exc:  # noqa: BLE001
        app.state.baseline_store = None
        logger.warning("ROI 基线库初始化失败：%s", exc)
    app.state.registry = registry
    app.state.client = client
    app.state.orchestrator = Orchestrator(client, registry, settings.agent_mode)


    app.state.form_sessions: dict[str, dict[str, Any]] = {}
    app.state.chat_sessions: dict[str, list[dict[str, Any]]] = {}
    app.state.chat_session_touched: dict[str, float] = {}
    app.state.chat_entities: dict[str, dict[str, str]] = {}


    app.state.audit_error = None
    store = None
    try:
        schema = load_audit_schema()
        execution_config = load_execution_config()
        # 真实写库模式的硬性前置条件：缺令牌直接拒绝启动，不能被降级分支吞掉。
        execution_config.validate_startup()
        app.state.execution_mode = execution_config.mode
        app.state.execution_config = execution_config
        store = AuditStore(schema)
        store.initialize()
        app.state.store = store
        app.state.executor = build_executor(execution_config, store)
        app.state.audit_schema = schema
    except StartupConfigError:
        raise
    except Exception as exc:
        app.state.store = None
        app.state.executor = None
        app.state.audit_schema = None
        app.state.audit_error = str(exc)


    sweep_config = SweepConfig.from_env()
    app.state.sweep_config = sweep_config
    app.state.staleness_sweeper = None
    app.state.sweep_task = None
    app.state.sweep_error = None
    if store is not None and sweep_config.enabled:
        try:
            sweeper = StalenessSweeper(store, adapter, sweep_config)
            app.state.staleness_sweeper = sweeper

            startup_sweep = await asyncio.to_thread(sweeper.sweep_once)
            if startup_sweep.get("stale"):
                logger.info(
                    "启动时建议时效巡检：检查 %s 条，失效 %s 条，已拒绝 %s 条",
                    startup_sweep.get("checked"),
                    startup_sweep.get("stale"),
                    startup_sweep.get("rejected"),
                )
            app.state.sweep_task = asyncio.create_task(_suggestion_sweep_loop(sweeper))
        except Exception as exc:
            app.state.sweep_error = str(exc)
            logger.warning("建议时效巡检初始化失败：%s", exc)

    try:
        yield
    finally:
        task = getattr(app.state, "sweep_task", None)
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="通用 WMS AI 接入服务", version="0.1.0", lifespan=lifespan)




_cors_raw = os.environ.get(
    "AI_CORS_ORIGINS",
    "http://localhost:8888,http://127.0.0.1:8888,http://localhost:5173,http://127.0.0.1:5173",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _cors_raw.split(",") if o.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-WMS-Token"],
)


@app.middleware("http")
async def limit_request_body(request: Request, call_next: Callable[[Request], Awaitable[Any]]) -> Any:
    raw_length = request.headers.get("content-length")
    if raw_length:
        try:
            if int(raw_length) > MAX_REQUEST_BODY_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "请求内容过大，请精简后重试（上限 10KB）"},
                )
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Content-Length 格式错误"})
    return await call_next(request)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="自然语言问题")
    session_id: str = Field("", description="多轮会话ID；空表示新会话")
    warehouse_codes: list[str] = Field(
        default_factory=list, description="调用方授予的仓库范围；空表示服务级全仓查询"
    )
    user_id: str = Field("", description="调用方用户标识，用于审计与后续行级权限")


def _chat_query_scope(request: ChatRequest, http_request: Request) -> dict[str, Any]:
    """合并请求体与网关头部的数据范围；未传范围时不限制。"""
    header_codes = [
        item.strip()
        for item in http_request.headers.get("X-WMS-Warehouse-Codes", "").split(",")
        if item.strip()
    ]
    return {
        "warehouse_codes": list(request.warehouse_codes or header_codes),
        "user_id": request.user_id or http_request.headers.get("X-WMS-User", ""),
    }


_CONTEXT_REWRITE_PROMPT = """根据对话历史，把用户最新提问改写成不依赖上下文的完整问题。
只输出改写后的问题；如果原问题已经完整，原样输出。
保留历史中出现过的真实编码和单号，不要新增任何不存在的编号。

对话历史：
{history}

最新提问：{question}
改写后："""


_ENTITY_PATTERNS: dict[str, re.Pattern[str]] = {
    "sku_code": re.compile(
        r"((?:SKU|物料编码|物料)[:：]?\s*-?[A-Za-z0-9][A-Za-z0-9_\-]{1,})", re.I
    ),
    "warehouse_code": re.compile(r"(?:仓库|库区)[:：]?\s*([A-Za-z0-9][A-Za-z0-9_\-]{1,})", re.I),
    "order_no": re.compile(r"(?:入库单|出库单|波次|订单)[:：]?\s*(\d{6,})"),
    "location_code": re.compile(r"库位[:：]?\s*([A-Za-z0-9][A-Za-z0-9_\-]{2,})", re.I),
}
_PRONOUN_RE = re.compile(r"它|这个|那个|刚才|上面|这单|该物料|该仓库")


def _normalize_entity_value(key: str, value: str) -> str:
    """去掉中文标签，只留真实编码；SKU-A1 这种编码前缀必须保留。"""
    value = value.strip()
    if key == "sku_code":
        value = re.sub(r"^(?:物料编码|物料)[:：]?\s*", "", value)
        value = re.sub(r"^SKU[:：]\s*", "", value, flags=re.I)
    return value


def _extract_chat_entities(text: str, existing: dict[str, str] | None = None) -> dict[str, str]:
    """显式维护会话实体表，给 14B 指代消解提供确定性锚点。"""
    merged = dict(existing or {})
    for key, pattern in _ENTITY_PATTERNS.items():
        match = pattern.search(text)
        if match:
            merged[key] = _normalize_entity_value(key, match.group(1))
    return merged


def _entity_hint(entities: dict[str, str]) -> str:
    labels = {
        "sku_code": "物料", "warehouse_code": "仓库",
        "order_no": "单据", "location_code": "库位",
    }
    parts = [f"{labels[key]}={value}" for key, value in entities.items() if value]
    return f"（已确认上下文实体：{'、'.join(parts)}）" if parts else ""


def _extractive_history_summary(history: list[dict[str, Any]]) -> str:
    """长会话只保留最近 12 轮，旧轮次做抽取式摘要，避免上下文无限增长。"""
    older = history[:-12]
    if not older:
        return ""
    lines = [
        f"用户：{str(turn.get('q') or '')[:120]} 助手：{str(turn.get('a') or '')[:120]}"
        for turn in older[-8:]
    ]
    return "早期对话摘要：" + "；".join(lines)


async def _resolve_chat_context(
    client: Any,
    history: list[dict[str, Any]],
    question: str,
    entities: dict[str, str] | None = None,
) -> str:
    """Resolve pronouns and implicit entities from the recent conversation turns."""
    if not history:
        return question
    entity_hint = _entity_hint(entities or {})
    if entity_hint and _PRONOUN_RE.search(question):
        question = f"{question}{entity_hint}"
    lines: list[str] = []
    for turn in history[-6:]:
        q = str(turn.get("q") or "")[:300]
        a = str(turn.get("a") or "")[:300]
        lines.append(f"用户：{q}\n助手：{a}")
    summary = _extractive_history_summary(history)
    if summary:
        lines.insert(0, summary)
    prompt = _CONTEXT_REWRITE_PROMPT.format(
        history="\n".join(lines), question=question
    )
    try:
        response = await client.chat(
            [{"role": "user", "content": prompt}], options={"temperature": 0}
        )
        text = (message_content(response) or "").strip()
        text = text.splitlines()[0].strip() if text else ""
        if text and len(text) <= 500:
            return text
    except Exception:
        pass
    return question


class FormChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="用户这句话")
    session_id: str = Field("", description="填表会话ID；空表示新会话")
    form_key: str = Field("", description="指定表单key；空则由意图识别自动判断")
    mode: str = Field("", description="create=新增；update=修改；空=从话里自动识别")
    keyword: str = Field("", description="修改模式下用于定位记录的编码/名称；空则从话里抽取")


class ApproveRequest(BaseModel):
    approver: str = Field(..., min_length=1, description="审批人，必填")
    note: str = ""


class RejectRequest(BaseModel):
    approver: str = Field(..., min_length=1, description="审批人，必填")
    reason: str = Field(..., min_length=1, description="拒绝原因，必填")


class RollbackRequest(BaseModel):
    actor: str = Field(..., min_length=1, description="回滚操作人，必填")
    note: str = ""


class ExecutionTraceRequest(BaseModel):
    ""

    actor: str = Field(..., min_length=1, description="确认执行的操作人，必填")
    execution_type: str = Field(..., min_length=1, description="wave_created / wave_issued / putaway_issued 等")
    external_id: str | int = Field(..., description="真实波次/任务ID，用于幂等键")
    external_no: str = Field(..., min_length=1, description="波次号/单号，供前端展示")
    detail: dict[str, Any] = Field(default_factory=dict, description="结构化执行补充信息")


class OperationLogRequest(BaseModel):
    ""

    actor: str = Field(..., min_length=1, description="操作人，必填")
    execution_type: str = Field(..., min_length=1, description="form_create_<form_key> 等操作类型")
    external_id: str | int = Field(..., description="真实单据ID，用于展示")
    external_no: str = Field(..., min_length=1, description="真实单据号/名称")
    detail: dict[str, Any] = Field(default_factory=dict, description="结构化补充信息")


class CreateSuggestionRequest(BaseModel):
    suggestion_type: str = Field(..., min_length=1)
    content: dict[str, Any] = Field(..., description="AI 建议内容 JSON，只读草稿")
    input_params: dict[str, Any] = Field(default_factory=dict)
    adapter: str = ""
    agent_mode: str = "native"


def _audit_guard() -> None:
    if getattr(app.state, "store", None) is None:
        raise HTTPException(
            status_code=503,
            detail=f"审计存储不可用: {getattr(app.state, 'audit_error', '未知错误')}",
        )


def _audit_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, AuditNotFound):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, AuditConflict):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail=str(exc))


def _suggestion_result_count(content: Any) -> int:
    if not isinstance(content, dict):
        return 0
    count = content.get("count")
    if isinstance(count, int):
        return count
    data = content.get("data")
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        for key in ("items", "rows", "data", "list"):
            value = data.get(key)
            if isinstance(value, list):
                return len(value)
    return 0


def _suggestion_actionable(suggestion_type: str, content: Any) -> bool:
    """判断工具结果是否包含真正可审批、可执行的业务内容。"""
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except Exception:
            return False
    if not isinstance(content, dict):
        return False
    data = content.get("data")
    if not isinstance(data, list) or not data:
        return False

    qty_keys_by_type = {
        "suggest_replenishment": ("suggested_qty", "建议数量"),
        "suggest_transfer": ("suggested_qty", "调拨数量"),
        "wms_recommend_putaway": ("alloc_qty", "应收数量", "qty"),
        "suggest_locations": ("qty", "alloc_qty"),
    }
    qty_keys = qty_keys_by_type.get(suggestion_type, ())

    for row in data:
        if not isinstance(row, dict):
            continue
        if not any(value not in (None, "", [], {}) for value in row.values()):
            continue
        if qty_keys:
            qty_value = next((row[key] for key in qty_keys if row.get(key) is not None), None)
            if qty_value is not None:
                try:
                    if float(qty_value) <= 0:
                        continue
                except (TypeError, ValueError):
                    pass
        return True
    return False


def _split_suggestion_content(suggestion_type: str, content: dict[str, Any]) -> list[dict[str, Any]]:
    """设备维护预测按设备拆成独立建议；其他类型保持原样。"""
    if suggestion_type != "predict_maintenance":
        return [content]
    data = content.get("data")
    if not isinstance(data, list) or len(data) <= 1:
        return [content]
    split: list[dict[str, Any]] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        if not row.get("device_name") and not row.get("device_code"):
            continue
        item = dict(content)
        item["data"] = [row]
        item["count"] = 1
        split.append(item)
    return split or [content]


async def _record_suggestion_calls(
    result: dict[str, Any],
) -> tuple[list[dict[str, Any]], str | None]:
    ""
    store = app.state.store
    audit_error: str | None = getattr(app.state, "audit_error", None)
    recorded: list[dict[str, Any]] = []
    if store is None:
        return recorded, audit_error
    try:
        history = await asyncio.to_thread(app.state.store.list, None, 200)
    except Exception:
        history = []
    seen = {
        str(row.get("identity_hash") or _suggestion_identity_hash(
            str(row.get("suggestion_type") or ""), row.get("content")
        ))
        for row in history
    }
    adapter = app.state.adapter.config.name
    agent_mode = app.state.settings.agent_mode
    execution_mode = getattr(app.state, "execution_mode", None) or "audit_only"
    for call in result.get("tool_calls") or []:
        if not isinstance(call, dict):
            continue
        name = str(call.get("name") or "")
        if name not in SUGGESTION_TOOLS:
            continue
        tool_result = call.get("result")
        if not isinstance(tool_result, dict) or not tool_result.get("ok"):
            continue
        # 空对象、0 补货量等没有可审批内容，不写入建议中心。
        for content_item in _split_suggestion_content(name, tool_result):
            if not _suggestion_actionable(name, content_item):
                continue
            fingerprint = _suggestion_identity_hash(name, content_item)
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            arguments = call.get("arguments")
            if not isinstance(arguments, dict):
                arguments = {}
            arguments = dict(arguments)
            arguments.update(algorithm_meta())
            tool_meta = tool_result.get("meta") or {}
            if isinstance(tool_meta, dict):
                for key in (
                    "as_of", "reason_code", "total_count", "returned_count", "truncated",
                    "basis", "source_inventory_limit", "warnings",
                ):
                    if key in tool_meta:
                        arguments[key] = tool_meta[key]
            try:
                row = await asyncio.to_thread(
                    store.create,
                    name,
                    adapter,
                    agent_mode,
                    execution_mode,
                    arguments,
                    content_item,
                )
            except Exception as exc:
                audit_error = str(exc)
                continue
            recorded.append(
                {
                    "id": row.get("id"),
                    "status": "pending",
                    "suggestion_type": name,
                }
            )
        continue
    return recorded, audit_error


DEFAULT_HEALTH_CACHE_TTL = 5.0
HealthProbe = tuple[bool, str | None, dict[str, Any]]


def _health_cache_ttl() -> float:
    ""
    raw = os.environ.get("HEALTH_CACHE_TTL")
    if raw is None or not str(raw).strip():
        return DEFAULT_HEALTH_CACHE_TTL
    try:
        return max(0.0, float(str(raw).strip()))
    except (TypeError, ValueError):
        return DEFAULT_HEALTH_CACHE_TTL


class HealthProbeCache:
    ""

    def __init__(self, ttl: float) -> None:
        self.ttl = max(0.0, float(ttl))
        self._lock = asyncio.Lock()
        self._expires_at = 0.0
        self._value: HealthProbe | None = None

    async def get_or_probe(
        self, probe: Callable[[], Awaitable[HealthProbe]]
    ) -> HealthProbe:
        if self.ttl <= 0:
            return await probe()
        now = time.monotonic()
        if self._value is not None and now < self._expires_at:
            return self._value
        async with self._lock:
            now = time.monotonic()
            if self._value is not None and now < self._expires_at:
                return self._value
            value = await probe()
            self._value = value
            self._expires_at = time.monotonic() + self.ttl
            return value


def _get_health_cache() -> HealthProbeCache:
    ttl = _health_cache_ttl()
    cache = getattr(app.state, "health_cache", None)
    if not isinstance(cache, HealthProbeCache) or cache.ttl != ttl:
        cache = HealthProbeCache(ttl)
        app.state.health_cache = cache
    return cache


@app.get("/health")
async def health() -> dict[str, Any]:
    adapter: SqlAdapter = app.state.adapter
    client: Any = app.state.client
    settings = app.state.settings

    async def probe() -> HealthProbe:
        try:
            db_ok = bool(adapter.health_check())
            db_error = None
        except Exception as exc:
            db_ok, db_error = False, str(exc)
        return db_ok, db_error, await client.health()

    db_ok, db_error, llm_health = await _get_health_cache().get_or_probe(probe)
    audit_error = getattr(app.state, "audit_error", None)
    backend = str(getattr(settings, "llm_backend", "ollama") or "ollama")
    llm = {
        "backend": backend,
        "model": getattr(settings, "llm_model", "") or getattr(settings, "ollama_model", ""),
        "base_url": getattr(settings, "llm_base_url", "") or getattr(settings, "ollama_base_url", ""),
        "health": llm_health,
    }
    sweeper = getattr(app.state, "staleness_sweeper", None)
    sweep_config = getattr(app.state, "sweep_config", None)
    return {
        "status": "ok" if db_ok and llm_health.get("ok") else "degraded",
        "adapter": adapter.config.name,
        "dialect": adapter.config.dialect,
        "database": adapter.config.database,
        "db": {"ok": db_ok, "error": db_error},
        "llm": llm,

        "ollama": llm_health,
        "tools": app.state.registry.names(),
        "audit": {
            "ok": audit_error is None and getattr(app.state, "store", None) is not None,
            "error": audit_error,
            "mode": getattr(app.state, "execution_mode", None),
        },
        "suggestion_sweep": {
            "enabled": bool(sweep_config and sweep_config.enabled),
            "available": sweeper is not None,
            "interval_seconds": getattr(sweep_config, "interval_seconds", None),
            "lookback_limit": getattr(sweep_config, "lookback_limit", None),
            "last_swept_at": getattr(sweeper, "last_swept_at", None),
            "last_result": getattr(sweeper, "last_result", None),
            "error": getattr(app.state, "sweep_error", None),
        },
    }


@app.post("/chat")
async def chat(request: ChatRequest, http_request: Request) -> dict[str, Any]:
    orchestrator: Orchestrator = app.state.orchestrator

    token = http_request.headers.get("X-WMS-Token", "")
    wms_backend_tools.wms_token_var.set(token)
    query_scope_var.set(_chat_query_scope(request, http_request))
    settings: Any = app.state.settings
    wms_backend_tools.wms_base_var.set(settings.wms_backend_base_url)
    sessions: dict[str, list[dict[str, Any]]] = app.state.chat_sessions
    touched: dict[str, float] = app.state.chat_session_touched
    now_ts = time.time()
    for stale_sid in list(touched):
        if now_ts - touched[stale_sid] > CHAT_SESSION_TTL_SECONDS:
            touched.pop(stale_sid, None)
            sessions.pop(stale_sid, None)
            app.state.chat_entities.pop(stale_sid, None)
    if len(sessions) >= MAX_CHAT_SESSIONS and touched:
        oldest_sid = min(touched, key=lambda key: touched[key])
        touched.pop(oldest_sid, None)
        sessions.pop(oldest_sid, None)
        app.state.chat_entities.pop(oldest_sid, None)

    sid = request.session_id.strip() or f"chat-{int(now_ts * 1000)}-{os.getpid()}"
    history = sessions.get(sid, [])
    entities = _extract_chat_entities(
        request.message, app.state.chat_entities.get(sid, {})
    )
    question = await _resolve_chat_context(app.state.client, history, request.message, entities)
    try:
        result = await orchestrator.answer(question)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Agent 执行失败 [{type(exc).__name__}]: {exc or '无错误详情'}") from exc
    if not result.get("irrelevant"):
        sessions[sid] = (history + [{"q": request.message, "a": result["answer"]}])[-20:]
        touched[sid] = now_ts
        app.state.chat_entities[sid] = _extract_chat_entities(result["answer"], entities)
    elif sid in sessions:
        touched[sid] = now_ts
    suggestions, audit_error = await _record_suggestion_calls(result)
    response: dict[str, Any] = {
        "question": request.message,
        "resolved_question": question,
        "session_id": sid,
        "answer": result["answer"],
        "mode": result["mode"],
        "tool_calls": result["tool_calls"],
        "warnings": result.get("warnings", []),
        "adapter": app.state.adapter.config.name,
        "suggestions": suggestions,
    }
    if audit_error:
        response["audit_error"] = audit_error
    return response


@app.post("/chat/reset")
async def reset_chat(request: dict[str, Any]) -> dict[str, Any]:
    sid = str(request.get("session_id") or "").strip()
    if sid:
        app.state.chat_sessions.pop(sid, None)
        app.state.chat_session_touched.pop(sid, None)
        app.state.chat_entities.pop(sid, None)
    return {"reset": bool(sid)}


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest, http_request: Request) -> StreamingResponse:
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    async def worker() -> None:
        try:
            orchestrator: Orchestrator = app.state.orchestrator
            token = http_request.headers.get("X-WMS-Token", "")
            wms_backend_tools.wms_token_var.set(token)
            query_scope_var.set(_chat_query_scope(request, http_request))
            settings: Any = app.state.settings
            wms_backend_tools.wms_base_var.set(settings.wms_backend_base_url)
            sessions: dict[str, list[dict[str, Any]]] = app.state.chat_sessions
            touched: dict[str, float] = app.state.chat_session_touched
            now_ts = time.time()
            for stale_sid in list(touched):
                if now_ts - touched[stale_sid] > CHAT_SESSION_TTL_SECONDS:
                    touched.pop(stale_sid, None)
                    sessions.pop(stale_sid, None)
                    app.state.chat_entities.pop(stale_sid, None)
            if len(sessions) >= MAX_CHAT_SESSIONS and touched:
                oldest_sid = min(touched, key=lambda key: touched[key])
                touched.pop(oldest_sid, None)
                sessions.pop(oldest_sid, None)
                app.state.chat_entities.pop(oldest_sid, None)

            sid = request.session_id.strip() or f"chat-{int(now_ts * 1000)}-{os.getpid()}"
            history = sessions.get(sid, [])
            entities = _extract_chat_entities(
                request.message, app.state.chat_entities.get(sid, {})
            )
            question = await _resolve_chat_context(
                app.state.client, history, request.message, entities
            )

            def emit(stage: str, text: str) -> None:
                queue.put_nowait({"stage": stage, "text": text})

            result = await orchestrator.answer(question, on_progress=emit)
            if not result.get("irrelevant"):
                sessions[sid] = (history + [{"q": request.message, "a": result["answer"]}])[-20:]
                touched[sid] = now_ts
                app.state.chat_entities[sid] = _extract_chat_entities(result["answer"], entities)
            elif sid in sessions:
                touched[sid] = now_ts
            suggestions, audit_error = await _record_suggestion_calls(result)
            payload: dict[str, Any] = {
                "question": request.message,
                "resolved_question": question,
                "session_id": sid,
                "answer": result["answer"],
                "mode": result["mode"],
                "tool_calls": result["tool_calls"],
                "warnings": result.get("warnings", []),
                "adapter": app.state.adapter.config.name,
                "suggestions": suggestions,
            }
            if audit_error:
                payload["audit_error"] = audit_error
            queue.put_nowait({"stage": "final", "payload": payload})
        except asyncio.CancelledError:
            queue.put_nowait({"stage": "cancelled", "text": "请求已取消，已停止后续推理"})
            raise
        except Exception as exc:
            queue.put_nowait(
                {"stage": "error", "text": f"Agent 执行失败 [{type(exc).__name__}]: {exc or '无错误详情'}"}
            )

    worker_task = asyncio.create_task(worker())

    async def events():
        completed = False
        try:
            while True:
                item = await queue.get()
                yield "data: " + json.dumps(item, ensure_ascii=False) + "\n\n"
                if item.get("stage") in ("final", "error", "cancelled"):
                    completed = True
                    break
        finally:
            if not completed and not worker_task.done():
                worker_task.cancel()
                try:
                    await worker_task
                except asyncio.CancelledError:
                    pass
                except Exception:
                    logger.exception("流式聊天后台任务异常")

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/forms")
async def list_forms() -> dict[str, Any]:
    ""
    forms = form_filler.list_forms()
    return {"forms": forms, "confirm_mode": "preview_only"}


@app.post("/form/chat")
async def form_chat(request: FormChatRequest) -> dict[str, Any]:
    ""
    client: Any = app.state.client
    sessions: dict[str, dict[str, Any]] = app.state.form_sessions
    sid = request.session_id.strip() or f"form-{int(time.time() * 1000)}-{os.getpid()}"

    session = sessions.get(sid)
    load_note = ""
    if session is None:
        form_key = request.form_key.strip()
        if not form_key:
            form_key = await form_filler.detect_form(request.message, client) or ""
        if not form_key:
            return {
                "session_id": sid, "form": None,
                "answer": "我理解您想填一张表单，但没识别到是哪一张。请明确说要填什么，例如【新建入库单】。",
            }

        mode = request.mode if request.mode in {"create", "update"} else form_filler.detect_form_mode(request.message)
        collected: dict[str, Any] = {}
        if mode == "update":
            keyword = request.keyword.strip() or form_filler.extract_update_keyword(request.message, client)
            cfg = form_filler.load_config()
            form = (cfg.get("forms") or {}).get(form_key) or {}
            if keyword:
                adapter: Any = app.state.adapter
                existing, load_note = entity_tools.load_existing_values(
                    form_key, keyword, adapter.connection_kwargs, form, request.message
                )
                collected.update(existing)
            else:
                load_note = "请告诉我要修改哪一条（例如编码或名称），我来加载现有信息。"
        session = {"form_key": form_key, "collected": collected, "mode": mode}
        sessions[sid] = session

    form_key = session["form_key"]
    mode = session.get("mode", "create")


    extracted = await form_filler.extract_fields(form_key, request.message, client, mode=mode)
    if extracted:
        session["collected"].update({k: v for k, v in extracted.items() if v not in (None, "")})

    state = form_filler.build_form_state(form_key, session["collected"], mode=mode)
    state["session_id"] = sid
    state.setdefault("form_key", form_key)
    if state.get("error"):
        state["answer"] = state["error"]
        return state
    state["answer"] = state.get("question") or (
        load_note if load_note else
        f"{state.get('title', '')}信息已收集齐全，请在表单中核对后点击确认。"
    )
    return state


class ActionResolveRequest(BaseModel):
    message: str = Field(..., min_length=1, description="用户原话")
    action: str = Field("", description="动作 key；空则从话里自动识别")


def _load_action_definitions() -> dict[str, Any]:
    import yaml
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "action_definitions.yaml")
    try:
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _detect_action(text: str, actions: dict[str, Any]) -> str:
    # 必须取最长匹配：「提交质检」同时包含「质检」，若按配置顺序命中 qc_start 会执行错动作。
    best_key = ""
    best_len = 0
    for key, spec in (actions.get("actions") or {}).items():
        for kw in spec.get("keywords") or []:
            word = str(kw)
            if word and word in text and len(word) > best_len:
                best_key = str(key)
                best_len = len(word)
    return best_key


def _extract_action_keyword(text: str, action_key: str, actions: dict[str, Any]) -> str:
    # 去掉动作词和常见语气词，剩下的当作单据定位线索。
    spec = (actions.get("actions") or {}).get(action_key) or {}
    cleaned = str(text or "")
    for kw in sorted((str(k) for k in (spec.get("keywords") or [])), key=len, reverse=True):
        cleaned = cleaned.replace(kw, " ")
    cleaned = re.sub(r"[，,。；;：:！!？?、\s]+", " ", cleaned).strip()
    cleaned = re.sub(
        r"^(请|帮我|给我|我要|麻烦|现在|帮忙|一下|把|对|将|的|单据|这张|那张)+",
        "", cleaned,
    ).strip()
    return cleaned


_ACTION_NO_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+){1,4}$|^\d{5,}$")
# 用户给出单号时直接按单号定位，避免「入库单 RK-xxx 收货」去掉动作词后残留「入库单」导致模糊匹配。
_DOC_NO_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+){1,4}|\d{5,}")


@app.post("/action/resolve")
async def resolve_action(request: ActionResolveRequest) -> dict[str, Any]:
    """流程作业动作定位：精确输入直接给唯一单据，模糊输入返回候选让用户选。"""
    actions = _load_action_definitions()
    text = str(request.message or "").strip()
    action_key = str(request.action or "").strip() or _detect_action(text, actions)
    spec = (actions.get("actions") or {}).get(action_key)
    if not spec:
        return {"ok": False, "action": action_key, "error": "未识别到可执行的作业动作"}

    doc_hits = _DOC_NO_RE.findall(text)
    doc_no = max(doc_hits, key=len) if doc_hits else ""
    keyword = doc_no or _extract_action_keyword(text, action_key, actions)
    adapter: Any = app.state.adapter
    try:
        settings = actions.get("settings") or {}
        limit = max(1, min(int(settings.get("candidate_limit", 50)), 200))
        result = entity_tools.lookup_record(
            str(spec.get("entity") or ""), keyword, adapter.connection_kwargs, limit
        )
    except Exception as exc:
        return {"ok": False, "action": action_key, "error": f"定位单据失败：{exc}"}

    rows = result.get("rows") or []
    exact = bool(doc_no and _ACTION_NO_RE.fullmatch(keyword) and len(rows) == 1)
    return {
        "ok": True,
        "action": action_key,
        "title": spec.get("title") or action_key,
        "entity": spec.get("entity") or "",
        "component": spec.get("component") or "",
        "mode": spec.get("mode") or "dialog",
        "api": spec.get("api") or "",
        "keyword": keyword,
        "match": "exact" if exact else "fuzzy",
        "hint": spec.get("hint") or "请选择要操作的单据",
        "columns": result.get("columns") or [],
        "labels": result.get("labels") or {},
        "rows": rows,
        "count": len(rows),
    }


@app.get("/tools")
async def tools() -> dict[str, Any]:
    registry = app.state.registry
    return {
        "tools": registry.describe(),
        "ollama_tools": registry.ollama_tools(),
        "write_tools": WRITE_TOOL_STUBS,
    }


@app.get("/suggestions")
async def list_suggestions(
    status: str | None = None,
    suggestion_type: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    _audit_guard()
    fetch_limit = min(max(int(limit) * 6, 100), 500)
    try:
        # 数据源头按业务身份全局去重（跨天/跨状态同身份只返回最新一条），
        # 不再依赖前端或 Python 层兜底——避免 limit 截断导致旧快照占满名额。
        raw = await asyncio.to_thread(
            app.state.store.list_deduped, status, suggestion_type, fetch_limit
        )
    except Exception as exc:
        raise _audit_http_error(exc) from exc
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in raw:
        row_type = str(row.get("suggestion_type") or "")
        if suggestion_type and row_type != suggestion_type:
            continue
        if not _suggestion_actionable(row_type, row.get("content")):
            continue
        # 用业务身份去重（与写入层同一算法）：同一业务对象只返回最新一条。
        # 优先用已落库的 identity_hash，老数据缺失时按内容实时计算。
        fingerprint = str(
            row.get("identity_hash")
            or _suggestion_identity_hash(row_type, row.get("content"))
        )
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        items.append(row)
        if len(items) >= limit:
            break
    return {"items": items, "count": len(items)}


@app.post("/suggestions", status_code=201)
async def create_suggestion(payload: CreateSuggestionRequest) -> dict[str, Any]:
    _audit_guard()
    adapter = payload.adapter or app.state.adapter.config.name
    agent_mode = payload.agent_mode or app.state.settings.agent_mode
    execution_mode = getattr(app.state, "execution_mode", None) or "audit_only"
    try:
        row = await asyncio.to_thread(
            app.state.store.create,
            payload.suggestion_type,
            adapter,
            agent_mode,
            execution_mode,
            payload.input_params,
            payload.content,
        )
    except Exception as exc:
        raise _audit_http_error(exc) from exc
    return {"suggestion": row}


@app.post("/suggestions/sweep")
async def sweep_suggestions() -> dict[str, Any]:
    ""
    sweeper = getattr(app.state, "staleness_sweeper", None)
    if sweeper is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "建议时效巡检不可用: "
                f"{getattr(app.state, 'sweep_error', None) or '审计存储不可用或未启用'}"
            ),
        )
    result = await asyncio.to_thread(sweeper.sweep_once)
    config = getattr(app.state, "sweep_config", None)
    return {
        "sweep": result,
        "config": {
            "enabled": bool(config and config.enabled),
            "interval_seconds": getattr(config, "interval_seconds", None),
            "lookback_limit": getattr(config, "lookback_limit", None),
            "actionable_status": getattr(config, "actionable_status", None),
        },
        "last_swept_at": sweeper.last_swept_at,
    }


@app.get("/suggestions/{suggestion_id}")
async def get_suggestion(suggestion_id: int) -> dict[str, Any]:
    _audit_guard()
    try:
        row = await asyncio.to_thread(app.state.store.get, suggestion_id)
    except Exception as exc:
        raise _audit_http_error(exc) from exc
    if row is None:
        raise HTTPException(status_code=404, detail=f"建议不存在: {suggestion_id}")
    return {"suggestion": row}


@app.get("/suggestions/{suggestion_id}/log")
async def get_approval_log(suggestion_id: int) -> dict[str, Any]:
    _audit_guard()
    try:
        items = await asyncio.to_thread(app.state.store.approval_log, suggestion_id)
    except Exception as exc:
        raise _audit_http_error(exc) from exc
    return {"suggestion_id": suggestion_id, "items": items, "count": len(items)}


@app.post("/operation-logs")
async def record_operation_log(payload: OperationLogRequest) -> dict[str, Any]:
    ""
    _audit_guard()
    try:
        return await asyncio.to_thread(
            app.state.store.record_operation_log,
            payload.actor,
            payload.execution_type,
            str(payload.external_id),
            payload.external_no,
            payload.detail,
        )
    except Exception as exc:
        raise _audit_http_error(exc) from exc


@app.get("/execution-traces")
async def get_all_execution_traces() -> dict[str, Any]:
    ""
    _audit_guard()
    try:
        items = await asyncio.to_thread(app.state.store.all_execution_traces)
    except Exception as exc:
        raise _audit_http_error(exc) from exc
    return {"items": items, "count": len(items)}


@app.get("/suggestions/{suggestion_id}/execution-trace")
async def get_execution_trace(suggestion_id: int) -> dict[str, Any]:
    ""
    _audit_guard()
    try:
        items = await asyncio.to_thread(app.state.store.execution_traces, suggestion_id)
    except Exception as exc:
        raise _audit_http_error(exc) from exc
    return {"suggestion_id": suggestion_id, "items": items, "count": len(items)}


@app.post("/suggestions/{suggestion_id}/execution-trace")
async def record_execution_trace(
    suggestion_id: int, payload: ExecutionTraceRequest
) -> dict[str, Any]:
    ""
    _audit_guard()
    try:
        return await asyncio.to_thread(
            app.state.store.record_execution_trace,
            suggestion_id,
            payload.actor,
            payload.execution_type,
            str(payload.external_id),
            payload.external_no,
            payload.detail,
        )
    except Exception as exc:
        raise _audit_http_error(exc) from exc


@app.post("/suggestions/{suggestion_id}/approve")
async def approve_suggestion(
    suggestion_id: int, payload: ApproveRequest
) -> dict[str, Any]:
    _audit_guard()
    try:
        approved = await asyncio.to_thread(
            app.state.store.approve, suggestion_id, payload.approver, payload.note
        )
        outcome = await asyncio.to_thread(app.state.executor.execute, approved)
        final = await asyncio.to_thread(
            app.state.store.mark_execution,
            suggestion_id,
            outcome.status,
            outcome.as_dict(),
        )
    except Exception as exc:
        raise _audit_http_error(exc) from exc
    return {"suggestion": final, "execution": outcome.as_dict()}


@app.post("/suggestions/{suggestion_id}/reject")
async def reject_suggestion(
    suggestion_id: int, payload: RejectRequest
) -> dict[str, Any]:
    _audit_guard()
    try:
        row = await asyncio.to_thread(
            app.state.store.reject, suggestion_id, payload.approver, payload.reason
        )
    except Exception as exc:
        raise _audit_http_error(exc) from exc
    return {"suggestion": row}


@app.post("/suggestions/{suggestion_id}/rollback")
async def rollback_suggestion(
    suggestion_id: int, payload: RollbackRequest
) -> dict[str, Any]:
    ""
    _audit_guard()
    execution_config = getattr(app.state, "execution_config", None) or load_execution_config()
    try:
        row = await asyncio.to_thread(
            app.state.store.rollback,
            suggestion_id,
            payload.actor,
            execution_config,
            payload.note,
        )
    except Exception as exc:
        raise _audit_http_error(exc) from exc
    return {
        "suggestion": row,
        "rollback": {
            "suggestion_id": suggestion_id,
            "actor": payload.actor,
            "status": row.get("status"),
            "note": payload.note,
        },
    }


@app.post("/suggestions/{suggestion_id}/cancel")
async def cancel_suggestion(
    suggestion_id: int, payload: RollbackRequest
) -> dict[str, Any]:
    """撤销审批：审批后尚未执行，只改审计状态，不做业务快照回滚。"""
    _audit_guard()
    try:
        row = await asyncio.to_thread(
            app.state.store.cancel, suggestion_id, payload.actor, payload.note
        )
    except Exception as exc:
        raise _audit_http_error(exc) from exc
    return {"suggestion": row}


@app.post("/suggestions/{suggestion_id}/retry")
async def retry_suggestion(
    suggestion_id: int, payload: RollbackRequest
) -> dict[str, Any]:
    """执行失败后回到 pending，必须重新审批才能再次执行。"""
    _audit_guard()
    try:
        row = await asyncio.to_thread(
            app.state.store.retry, suggestion_id, payload.actor, payload.note
        )
    except Exception as exc:
        raise _audit_http_error(exc) from exc
    return {"suggestion": row}


# ============================================================================
# 数字孪生仿真测试台（内部测试用途，不进入客户侧 AI Copilot 回答）
# 复用真实快照：待处理出库单 / 库位 / 设备；SimPy 只做资源竞争排队。
# ============================================================================
def _simulation_calibration(payload: SimulationScenario) -> dict[str, float]:
    """把请求中的现场标定参数透传给仿真引擎；0 表示沿用配置文件。"""
    return {
        "meters_per_grid": payload.meters_per_grid,
        "walk_speed_m_per_min": payload.walk_speed_m_per_min,
        "pick_minutes_per_stop": payload.pick_minutes_per_stop,
    }


def _load_simulation_snapshot(adapter: Any, warehouse_code: str) -> dict[str, Any]:
    return {
        "orders": adapter.pending_outbound_orders(warehouse_code=warehouse_code or None, limit=200),
        "locations": adapter.list_locations(warehouse_code=warehouse_code or None, limit=500),
        "devices": adapter.device_records(),
    }


@app.get("/simulation/scenarios")
async def simulation_scenarios() -> dict[str, Any]:
    return {
        "wave_strategies": list(WAVE_STRATEGIES),
        "routing_strategies": list(ROUTING_STRATEGIES),
        "engine": "simpy",
        "purpose": "内部仿真测试台：对真实快照做离散事件推演，结果不写入 WMS",
        "calibration_defaults": {
            key: float((load_algorithm_params().get("pick_path") or {}).get(key, 0) or 0)
            for key in ("meters_per_grid", "walk_speed_m_per_min", "pick_minutes_per_stop")
        },
    }


@app.post("/simulation/run")
async def simulation_run(payload: SimulationRunRequest, http_request: Request) -> dict[str, Any]:
    adapter = getattr(http_request.app.state, "adapter", None)
    if adapter is None:
        raise HTTPException(status_code=503, detail="数据库适配器未就绪")
    snapshot = await asyncio.to_thread(_load_simulation_snapshot, adapter, payload.warehouse_code)
    result = await asyncio.to_thread(
        run_simulation,
        orders=snapshot["orders"],
        locations=snapshot["locations"],
        devices=snapshot["devices"],
        warehouse_code=payload.warehouse_code,
        wave_strategy=payload.wave_strategy,
        routing_strategy=payload.routing_strategy,
        order_multiplier=payload.order_multiplier,
        breakdown_device=payload.breakdown_device,
        breakdown_at_minute=payload.breakdown_at_minute,
        breakdown_duration_minutes=payload.breakdown_duration_minutes,
        device_limit=payload.device_limit,
        seed=payload.seed,
        calibration=_simulation_calibration(payload),
        virtual_agv_count=payload.virtual_agv_count,
    )
    history: SimulationHistory | None = getattr(http_request.app.state, "simulation_history", None)
    if history is not None:
        run_id = history.save("run", result, result.get("scenario", {}))
        result = {**result, "run_id": run_id}
    return result


@app.post("/simulation/compare")
async def simulation_compare(payload: SimulationCompareRequest, http_request: Request) -> dict[str, Any]:
    adapter = getattr(http_request.app.state, "adapter", None)
    if adapter is None:
        raise HTTPException(status_code=503, detail="数据库适配器未就绪")
    snapshot = await asyncio.to_thread(_load_simulation_snapshot, adapter, payload.warehouse_code)
    common = {
        "orders": snapshot["orders"],
        "locations": snapshot["locations"],
        "devices": snapshot["devices"],
        "warehouse_code": payload.warehouse_code,
        "seed": payload.seed,
    }
    baseline = await asyncio.to_thread(
        run_simulation,
        **common,
        wave_strategy=payload.baseline.wave_strategy,
        routing_strategy=payload.baseline.routing_strategy,
        order_multiplier=payload.baseline.order_multiplier,
        breakdown_device=payload.baseline.breakdown_device,
        breakdown_at_minute=payload.baseline.breakdown_at_minute,
        breakdown_duration_minutes=payload.baseline.breakdown_duration_minutes,
        device_limit=payload.baseline.device_limit,
        calibration=_simulation_calibration(payload.baseline),
        virtual_agv_count=payload.baseline.virtual_agv_count,
    )
    candidate = await asyncio.to_thread(
        run_simulation,
        **common,
        wave_strategy=payload.candidate.wave_strategy,
        routing_strategy=payload.candidate.routing_strategy,
        order_multiplier=payload.candidate.order_multiplier,
        breakdown_device=payload.candidate.breakdown_device,
        breakdown_at_minute=payload.candidate.breakdown_at_minute,
        breakdown_duration_minutes=payload.candidate.breakdown_duration_minutes,
        device_limit=payload.candidate.device_limit,
        calibration=_simulation_calibration(payload.candidate),
        virtual_agv_count=payload.candidate.virtual_agv_count,
    )
    result = {
        "meta": algorithm_meta(comparison="simpy_scenarios"),
        "baseline": baseline,
        "candidate": candidate,
        "comparison": compare_scenarios(baseline, candidate),
    }
    history: SimulationHistory | None = getattr(http_request.app.state, "simulation_history", None)
    if history is not None:
        scenario = {
            "baseline": baseline.get("scenario", {}),
            "candidate": candidate.get("scenario", {}),
        }
        run_id = history.save("compare", result, scenario)
        result = {**result, "run_id": run_id}
    return result


@app.get("/simulation/history")
async def simulation_history(http_request: Request) -> dict[str, Any]:
    """列出可回放的仿真记录（进程内，重启清空）。"""
    history: SimulationHistory | None = getattr(http_request.app.state, "simulation_history", None)
    if history is None:
        raise HTTPException(status_code=503, detail="仿真历史未就绪")
    items = history.list()
    return {"items": items, "count": len(items), "note": "进程内存储，重启后清空；长期留档需另行导出"}


@app.get("/simulation/result/{run_id}")
async def simulation_result(run_id: str, http_request: Request) -> dict[str, Any]:
    """按 run_id 回放一次仿真（单场景或对比）的完整结果。"""
    history: SimulationHistory | None = getattr(http_request.app.state, "simulation_history", None)
    if history is None:
        raise HTTPException(status_code=503, detail="仿真历史未就绪")
    record = history.get(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="仿真记录不存在或已被清理")
    return record


# ============================================================================
# 数字孪生扩展能力（MAPF 时序拥堵 / JOBASRP 联合建模）
# 均为软件仿真模型，data_source=simulation，不接真实硬件、不写入 WMS。
# ============================================================================
class TwinMapfRequest(BaseModel):
    warehouse_code: str = Field("", description="仓库编码；空表示全部")
    agv_count: int = Field(3, ge=1, le=30, description="注入虚拟 AGV 台数（软件假设）")
    algorithm: str = Field("prioritized", description="MAPF 求解器：prioritized/wcbs/cbs/lacam/lns/pibt")


class TwinJobasrpRequest(BaseModel):
    warehouse_code: str = Field("", description="仓库编码；空表示全部")
    max_batch_size: int = Field(4, ge=1, le=10, description="单批最多订单数")
    switch_cost: float = Field(2.0, ge=0, le=100, description="批次切换成本假设（格）")
    improve_iterations: int = Field(40, ge=0, le=200, description="局部交换改进轮数")


@app.post("/twin/mapf")
async def twin_mapf(payload: TwinMapfRequest, http_request: Request) -> dict[str, Any]:
    """MAPF 多智能体时序拥堵仿真：真实库位建图 + 无冲突路径 + 拥堵热区。"""
    adapter = getattr(http_request.app.state, "adapter", None)
    if adapter is None:
        raise HTTPException(status_code=503, detail="数据库适配器未就绪")
    snapshot = await asyncio.to_thread(_load_simulation_snapshot, adapter, payload.warehouse_code)
    return await asyncio.to_thread(
        plan_mapf,
        orders=snapshot["orders"],
        locations=snapshot["locations"],
        agv_count=payload.agv_count,
        algorithm=payload.algorithm,
    )


@app.post("/twin/jobasrp")
async def twin_jobasrp(payload: TwinJobasrpRequest, http_request: Request) -> dict[str, Any]:
    """JOBASRP 联合建模：分批+分配+排序+路径的启发式仿真模型。"""
    adapter = getattr(http_request.app.state, "adapter", None)
    if adapter is None:
        raise HTTPException(status_code=503, detail="数据库适配器未就绪")
    snapshot = await asyncio.to_thread(_load_simulation_snapshot, adapter, payload.warehouse_code)
    return await asyncio.to_thread(
        solve_jobasrp,
        orders=snapshot["orders"],
        locations=snapshot["locations"],
        max_batch_size=payload.max_batch_size,
        switch_cost=payload.switch_cost,
        improve_iterations=payload.improve_iterations,
    )


# 进程内仿真 AGV 调度器单例（不接真实硬件；重启清空）
_simulated_agv_dispatch = SimulatedAgvAdapter()


class TwinAgvCommand(BaseModel):
    command: str = Field(..., description="assign / status / complete / cancel")
    agv_id: str = Field("", description="AGV 编号，如 AGV-1")
    target: str = Field("", description="目标库位编码")
    task_no: str = Field("", description="任务号")


@app.post("/twin/agv")
async def twin_agv(payload: TwinAgvCommand) -> dict[str, Any]:
    """AGV 调度标准接口的仿真实现：只登记命令、回显状态，不向真实硬件下发。"""
    if payload.command == "assign":
        if not payload.agv_id or not payload.target or not payload.task_no:
            raise HTTPException(status_code=400, detail="assign 需要 agv_id、target、task_no")
        return await asyncio.to_thread(
            _simulated_agv_dispatch.assign, payload.agv_id, payload.target, payload.task_no
        )
    if payload.command == "status":
        return await asyncio.to_thread(_simulated_agv_dispatch.status, payload.agv_id)
    if payload.command == "complete":
        if not payload.task_no:
            raise HTTPException(status_code=400, detail="complete 需要 task_no")
        return await asyncio.to_thread(_simulated_agv_dispatch.complete, payload.task_no)
    if payload.command == "cancel":
        if not payload.task_no:
            raise HTTPException(status_code=400, detail="cancel 需要 task_no")
        return await asyncio.to_thread(_simulated_agv_dispatch.cancel, payload.task_no)
    raise HTTPException(status_code=400, detail="未知 command，可用 assign/status/complete/cancel")


@app.get("/twin/device-signals")
async def twin_device_signals(node_ids: str = "") -> dict[str, Any]:
    """设备实时信号：复用 OPC UA 只读通道；明确标注真实/仿真/未连接。"""
    ids = [item.strip() for item in node_ids.split(",") if item.strip()] or None
    return await asyncio.to_thread(OpcUaSignalAdapter().read_status, ids)


class TwinVisionInput(BaseModel):
    image_path: str = Field(..., description="图片路径")
    scene: str = Field("picking", description="picking拣选 / palletizing码垛 / inventory盘点")


@app.post("/twin/vision")
async def twin_vision(payload: TwinVisionInput) -> dict[str, Any]:
    """视觉识别标准接口的样例验证实现：图片→结构化结果，明确标注非现场摄像头。"""
    return await asyncio.to_thread(
        SampleVisionAdapter().recognize, payload.image_path, payload.scene
    )


# ============================================================================
# 单据 OCR 核对（三单交叉校验 + 差异拦截审批，不自动写 WMS 业务表）
# ============================================================================
class OcrDocumentInput(BaseModel):
    text: str = Field("", description="已识别的单据文本；与 image_path 二选一")
    image_path: str = Field("", description="单据图片路径；需安装 RapidOCR")


class OcrReconcileRequest(BaseModel):
    receipt: OcrDocumentInput = Field(default_factory=OcrDocumentInput, description="收货单")
    shipment: OcrDocumentInput = Field(default_factory=OcrDocumentInput, description="发货单")
    invoice: OcrDocumentInput = Field(default_factory=OcrDocumentInput, description="发票")
    amount_tolerance_pct: float | None = Field(None, ge=0, le=100, description="金额差异容忍百分比；空则读 config/ocr_fields.yaml")
    amount_tolerance_abs: float | None = Field(None, ge=0, description="金额差异绝对容差（元）；空则读 config/ocr_fields.yaml")
    create_suggestion: bool = Field(False, description="是否把 blocking 差异写入审计建议供人工审批")


@app.get("/ocr/status")
async def ocr_status() -> dict[str, Any]:
    available = ocr_available()
    return {
        "engine": "RapidOCR" if available else "未安装",
        "available": available,
        "install_hint": "" if available else "pip install rapidocr onnxruntime",
        "note": "未安装时仍可用 text 字段传入已识别文本做三单校验",
    }


@app.post("/ocr/reconcile")
async def ocr_reconcile(payload: OcrReconcileRequest, http_request: Request) -> dict[str, Any]:
    result = await asyncio.to_thread(
        reconcile_documents,
        payload.receipt.model_dump(),
        payload.shipment.model_dump(),
        payload.invoice.model_dump(),
        payload.amount_tolerance_pct,
        payload.amount_tolerance_abs,
    )
    if result.get("error"):
        raise HTTPException(status_code=400, detail=result["error"])

    created = None
    if payload.create_suggestion and result["summary"]["blocking_count"] > 0:
        store = getattr(http_request.app.state, "store", None)
        if store is None:
            raise HTTPException(status_code=503, detail="审计库未就绪，无法登记差异")
        created = await asyncio.to_thread(
            store.create,
            "ocr_three_way_mismatch",
            getattr(http_request.app.state.adapter.config, "name", "admin_net_wms"),
            getattr(http_request.app.state.settings, "agent_mode", "native"),
            getattr(http_request.app.state, "execution_mode", None) or "audit_only",
            {
                "amount_tolerance_pct": payload.amount_tolerance_pct,
                "amount_tolerance_abs": payload.amount_tolerance_abs,
            },
            result,
        )
    return {**result, "suggestion": created}


@app.get("/analytics/roi")
async def analytics_roi(http_request: Request) -> dict[str, Any]:
    """ROI 指标看板：基于真实审计数据；无执行前后基线时收益类指标明确为空。"""
    store = getattr(http_request.app.state, "store", None)
    if store is None:
        raise HTTPException(status_code=503, detail="审计库未就绪")
    baseline_store = getattr(http_request.app.state, "baseline_store", None)
    return await asyncio.to_thread(compute_roi, store, baseline_store)


class BaselineInput(BaseModel):
    metric: str = Field(..., description="pick_path_distance / wave_distance / slotting_turnover")
    before_value: float = Field(..., gt=0, description="执行前基线，必须大于 0")
    after_value: float = Field(..., ge=0, description="执行后实测值")
    source: str = Field("real_execution", description="real_execution / simulation / manual")
    unit: str = Field("", description="单位：米 / 分钟 / 次等")
    biz_no: str = Field("", description="关联单号或仿真 run_id")
    note: str = Field("", description="口径说明")


@app.get("/analytics/roi/baselines")
async def analytics_roi_baselines(http_request: Request) -> dict[str, Any]:
    """列出执行前后成对基线；每条都标明 source，仿真数据不得冒充真实收益。"""
    baseline_store = getattr(http_request.app.state, "baseline_store", None)
    if baseline_store is None:
        raise HTTPException(status_code=503, detail="ROI 基线库未就绪")
    items = await asyncio.to_thread(baseline_store.list, 500)
    return {"items": items, "count": len(items)}


@app.post("/analytics/roi/baselines")
async def analytics_roi_baseline_add(payload: BaselineInput, http_request: Request) -> dict[str, Any]:
    """登记一条执行前后成对基线；真实执行请填 source=real_execution。"""
    baseline_store = getattr(http_request.app.state, "baseline_store", None)
    if baseline_store is None:
        raise HTTPException(status_code=503, detail="ROI 基线库未就绪")
    try:
        record_id = await asyncio.to_thread(
            baseline_store.add,
            payload.metric, payload.before_value, payload.after_value,
            payload.source, payload.unit, payload.biz_no, payload.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": record_id, "source": payload.source}
