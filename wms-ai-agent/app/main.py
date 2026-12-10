""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .adapters.sql_adapter import SqlAdapter
from .agent.llm_client import create_llm_client
from .agent.ollama_client import message_content
from .agent.orchestrator import Orchestrator
from .agent import form_filler
from .audit.config import load_audit_schema, load_execution_config
from .audit.executor import build_executor
from .audit.state import AuditConflict, AuditNotFound
from .audit.staleness import StalenessSweeper, SweepConfig
from .audit.store import AuditStore
from .config import get_settings, load_adapter
from .tools.algorithm_tools import register_algorithm_tools
from .tools import entity_tools
from .tools.entity_tools import register_entity_tools
from .tools.intelligence_tools import register_intelligence_tools
from .tools.inventory_tools import build_inventory_tools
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
    
    
    client = create_llm_client(settings)
    app.state.settings = settings
    app.state.adapter = adapter
    app.state.registry = registry
    app.state.client = client
    app.state.orchestrator = Orchestrator(client, registry, settings.agent_mode)

    
    app.state.form_sessions: dict[str, dict[str, Any]] = {}
    app.state.chat_sessions: dict[str, list[dict[str, Any]]] = {}
    app.state.chat_session_touched: dict[str, float] = {}

    
    app.state.audit_error = None
    try:
        schema = load_audit_schema()
        execution_config = load_execution_config()
        app.state.execution_mode = execution_config.mode
        app.state.execution_config = execution_config
        store = AuditStore(schema)
        store.initialize()
        app.state.store = store
        app.state.executor = build_executor(execution_config, store)
        app.state.audit_schema = schema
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
    allow_headers=["Content-Type"],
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


_CONTEXT_REWRITE_PROMPT = """根据对话历史，把用户最新提问改写成不依赖上下文的完整问题。
只输出改写后的问题；如果原问题已经完整，原样输出。
保留历史中出现过的真实编码和单号，不要新增任何不存在的编号。

对话历史：
{history}

最新提问：{question}
改写后："""


async def _resolve_chat_context(client: Any, history: list[dict[str, Any]], question: str) -> str:
    """Resolve pronouns and implicit entities from the recent conversation turns."""
    if not history:
        return question
    lines: list[str] = []
    for turn in history[-6:]:
        q = str(turn.get("q") or "")[:300]
        a = str(turn.get("a") or "")[:300]
        lines.append(f"用户：{q}\n助手：{a}")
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


async def _record_suggestion_calls(
    result: dict[str, Any],
) -> tuple[list[dict[str, Any]], str | None]:
    ""
    store = app.state.store
    audit_error: str | None = getattr(app.state, "audit_error", None)
    recorded: list[dict[str, Any]] = []
    if store is None:
        return recorded, audit_error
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
        arguments = call.get("arguments")
        if not isinstance(arguments, dict):
            arguments = {}
        try:
            row = await asyncio.to_thread(
                store.create,
                name,
                adapter,
                agent_mode,
                execution_mode,
                arguments,
                tool_result,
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
    settings: Any = app.state.settings
    wms_backend_tools.wms_base_var.set(settings.wms_backend_base_url)
    sessions: dict[str, list[dict[str, Any]]] = app.state.chat_sessions
    touched: dict[str, float] = app.state.chat_session_touched
    now_ts = time.time()
    for stale_sid in list(touched):
        if now_ts - touched[stale_sid] > CHAT_SESSION_TTL_SECONDS:
            touched.pop(stale_sid, None)
            sessions.pop(stale_sid, None)
    if len(sessions) >= MAX_CHAT_SESSIONS and touched:
        oldest_sid = min(touched, key=lambda key: touched[key])
        touched.pop(oldest_sid, None)
        sessions.pop(oldest_sid, None)

    sid = request.session_id.strip() or f"chat-{int(now_ts * 1000)}-{os.getpid()}"
    history = sessions.get(sid, [])
    question = await _resolve_chat_context(app.state.client, history, request.message)
    try:
        result = await orchestrator.answer(question)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Agent 执行失败 [{type(exc).__name__}]: {exc or '无错误详情'}") from exc
    if not result.get("irrelevant"):
        sessions[sid] = (history + [{"q": request.message, "a": result["answer"]}])[-20:]
        touched[sid] = now_ts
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
    return {"reset": bool(sid)}


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest, http_request: Request) -> StreamingResponse:
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    async def worker() -> None:
        try:
            orchestrator: Orchestrator = app.state.orchestrator
            token = http_request.headers.get("X-WMS-Token", "")
            wms_backend_tools.wms_token_var.set(token)
            settings: Any = app.state.settings
            wms_backend_tools.wms_base_var.set(settings.wms_backend_base_url)
            sessions: dict[str, list[dict[str, Any]]] = app.state.chat_sessions
            touched: dict[str, float] = app.state.chat_session_touched
            now_ts = time.time()
            for stale_sid in list(touched):
                if now_ts - touched[stale_sid] > CHAT_SESSION_TTL_SECONDS:
                    touched.pop(stale_sid, None)
                    sessions.pop(stale_sid, None)
            if len(sessions) >= MAX_CHAT_SESSIONS and touched:
                oldest_sid = min(touched, key=lambda key: touched[key])
                touched.pop(oldest_sid, None)
                sessions.pop(oldest_sid, None)

            sid = request.session_id.strip() or f"chat-{int(now_ts * 1000)}-{os.getpid()}"
            history = sessions.get(sid, [])
            question = await _resolve_chat_context(app.state.client, history, request.message)

            def emit(stage: str, text: str) -> None:
                queue.put_nowait({"stage": stage, "text": text})

            result = await orchestrator.answer(question, on_progress=emit)
            if not result.get("irrelevant"):
                sessions[sid] = (history + [{"q": request.message, "a": result["answer"]}])[-20:]
                touched[sid] = now_ts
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
    
    
    extracted = await form_filler.extract_fields(form_key, request.message, client)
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


@app.get("/tools")
async def tools() -> dict[str, Any]:
    registry = app.state.registry
    return {
        "tools": registry.describe(),
        "ollama_tools": registry.ollama_tools(),
        "write_tools": WRITE_TOOL_STUBS,
    }


@app.get("/suggestions")
async def list_suggestions(status: str | None = None, limit: int = 50) -> dict[str, Any]:
    _audit_guard()
    try:
        items = await asyncio.to_thread(app.state.store.list, status, limit)
    except Exception as exc:
        raise _audit_http_error(exc) from exc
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
