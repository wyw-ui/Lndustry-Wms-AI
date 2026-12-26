from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

BASE_DIR = Path(__file__).resolve().parents[1]


def load_dotenv(path: Path | None = None, override: bool = False) -> dict[str, str]:
    path = path or (BASE_DIR / ".env")
    loaded: dict[str, str] = {}
    if not path.exists():
        return loaded
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key:
            continue
        loaded[key] = value
        if override or key not in os.environ:
            os.environ[key] = value
    return loaded


@dataclass(frozen=True)
class Settings:
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_user: str = ""
    db_password: str = ""
    db_name: str = ""
    active_adapter: str = "admin_net_wms"
    adapter_dir: str = "config/adapters"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b"
    ollama_timeout_seconds: float = 180.0
    
    llm_backend: str = "ollama"  # ollama | vllm | openai
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    llm_num_ctx: int = 8192
    agent_mode: str = "auto"
    log_level: str = "INFO"
    
    wms_backend_base_url: str = "http://127.0.0.1:5005"
    # AGV 调度接入：simulation=本地仿真适配器；real_http=厂商 HTTP 协议。
    # 未配置 base_url 时强制回退 simulation，绝不把仿真伪装成真实硬件。
    agv_dispatch_mode: str = "simulation"
    agv_base_url: str = ""
    agv_token: str = ""

    @classmethod
    def from_env(cls) -> "Settings":
        def get(name: str, default: str = "") -> str:
            return os.environ.get(name, default)

        return cls(
            db_host=get("DB_HOST", "127.0.0.1"),
            db_port=int(get("DB_PORT", "3306")),
            db_user=get("DB_USER"),
            db_password=get("DB_PASSWORD"),
            db_name=get("DB_NAME"),
            active_adapter=get("ACTIVE_ADAPTER", "admin_net_wms"),
            adapter_dir=get("ADAPTER_DIR", "config/adapters"),
            ollama_base_url=get("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            ollama_model=get("OLLAMA_MODEL", "qwen2.5:3b"),
            ollama_timeout_seconds=float(get("OLLAMA_TIMEOUT_SECONDS", "180")),
            llm_backend=get("LLM_BACKEND", "ollama").strip().lower(),
            llm_base_url=get("LLM_BASE_URL", ""),
            llm_model=get("LLM_MODEL", ""),
            llm_api_key=get("LLM_API_KEY", ""),
            llm_num_ctx=int(get("LLM_NUM_CTX", "8192")),
            agent_mode=get("AGENT_MODE", "native"),
            log_level=get("LOG_LEVEL", "INFO"),
            wms_backend_base_url=get("WMS_BACKEND_BASE_URL", "http://127.0.0.1:5005"),
            agv_dispatch_mode=get("AGV_DISPATCH_MODE", "simulation").strip().lower(),
            agv_base_url=get("AGV_BASE_URL", "").strip(),
            agv_token=get("AGV_TOKEN", "").strip(),
        )

    @property
    def adapter_path(self) -> Path:
        candidate = Path(self.adapter_dir)
        if not candidate.is_absolute():
            candidate = BASE_DIR / candidate
        return candidate / f"{self.active_adapter}.yaml"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv()
    return Settings.from_env()


@dataclass(frozen=True)
class AdapterConfig:
    name: str
    description: str
    dialect: str
    database: str
    connection_env: dict[str, str]
    tables: dict[str, str]
    columns: dict[str, dict[str, str]]
    joins: dict[str, dict[str, Any]]
    derived: dict[str, str]
    enums: dict[str, dict[str, Any]]
    queries: dict[str, dict[str, Any]]
    source: Path = field(default_factory=Path)

    @classmethod
    def from_yaml(cls, path: Path) -> "AdapterConfig":
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return cls(
            name=data["name"],
            description=data.get("description", ""),
            dialect=data["dialect"],
            database=data["database"],
            connection_env=dict(data.get("connection", {}).get("env", {})),
            tables=dict(data["tables"]),
            columns={k: dict(v) for k, v in (data.get("columns") or {}).items()},
            joins={k: dict(v) for k, v in (data.get("joins") or {}).items()},
            derived=dict(data.get("derived") or {}),
            enums={k: dict(v) for k, v in (data.get("enums") or {}).items()},
            queries={k: dict(v) for k, v in data["queries"].items()},
            source=path,
        )

    def connection_kwargs(self, env: Mapping[str, str] | None = None) -> dict[str, Any]:
        values = env if env is not None else os.environ
        kwargs: dict[str, Any] = {}
        for key, env_name in self.connection_env.items():
            value = values.get(env_name)
            if value is None or value == "":
                raise ValueError(f"适配器 {self.name} 缺少连接环境变量 {env_name}")
            kwargs[key] = int(value) if key == "port" else value
        return kwargs


@lru_cache(maxsize=8)
def load_adapter(name: str | None = None, adapters_dir: str | None = None) -> AdapterConfig:
    settings = get_settings()
    name = name or settings.active_adapter
    directory = adapters_dir or settings.adapter_dir
    base = Path(directory)
    if not base.is_absolute():
        base = BASE_DIR / base
    path = base / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"找不到适配器配置: {path}")
    return AdapterConfig.from_yaml(path)
