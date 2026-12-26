""
from __future__ import annotations

import os
import sys
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import pymysql
import uvicorn
from fastapi import FastAPI, Request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.audit.config import ExecutionConfig  # noqa: E402
from app.config import BASE_DIR, load_dotenv  # noqa: E402

load_dotenv()
TEST_DATABASE = "wms_ai_test"
PROBE_TABLE = "mock_write_probe"
CONFIG = ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.yaml")


def _root_kwargs(database: str | None) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "host": os.environ["DB_HOST"],
        "port": int(os.environ["DB_PORT"]),
        "user": os.environ["DB_ROOT_USER"],
        "password": os.environ["DB_ROOT_PASSWORD"],
        "charset": "utf8mb4",
        "autocommit": True,
    }
    if database:
        kwargs["database"] = database
    return kwargs


def init_db() -> None:
    connection = pymysql.connect(**_root_kwargs(None))
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{TEST_DATABASE}` DEFAULT CHARSET utf8mb4"
            )
            cursor.execute(f"USE `{TEST_DATABASE}`")
            cursor.execute(
                f"""CREATE TABLE IF NOT EXISTS `{PROBE_TABLE}` (
                    `id` BIGINT NOT NULL AUTO_INCREMENT,
                    `suggestion_id` BIGINT NOT NULL,
                    `suggestion_type` VARCHAR(64) NOT NULL,
                    `content_json` TEXT NULL,
                    `approved_by` VARCHAR(128) NULL,
                    `status` VARCHAR(32) DEFAULT 'PROBE',
                    `remark` VARCHAR(255) NULL,
                    `created_at` DATETIME(6) NOT NULL,
                    PRIMARY KEY (`id`),
                    UNIQUE KEY `uk_suggestion` (`suggestion_id`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"""
            )
    finally:
        connection.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Mock WMS Backend (test only)", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"ok": True, "service": "mock-wms-backend", "database": TEST_DATABASE}


async def _write_probe(request: Request) -> dict[str, Any]:
    payload = await request.json()
    suggestion_id = int(payload.get("suggestion_id") or 0)
    import json

    connection = pymysql.connect(**_root_kwargs(TEST_DATABASE))
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"""INSERT IGNORE INTO `{PROBE_TABLE}`
                    (`suggestion_id`, `suggestion_type`, `content_json`, `approved_by`, `created_at`)
                    VALUES (%s,%s,%s,%s,%s)""",
                (
                    suggestion_id,
                    str(payload.get("suggestion_type") or ""),
                    json.dumps(payload.get("content") or {}, ensure_ascii=False),
                    str(payload.get("approved_by") or ""),
                    datetime.now(),
                ),
            )
    finally:
        connection.close()
    
    return {
        "code": 200,
        "message": "ok",
        "result": {
            "ok": True,
            "suggestion_id": suggestion_id,
            "business_key": f"MOCK-{suggestion_id}",
            "message": "mock write ok",
        },
    }





@app.get("/api/wms/postcheck")
async def postcheck_probe(suggestionId: int = 0) -> dict[str, Any]:
    """第 49 轮：postcheck 读回端点，供 api 模式 fail-closed 正链路验证。"""
    connection = pymysql.connect(**_root_kwargs(TEST_DATABASE))
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT `id`, `suggestion_id`, `status` FROM `{PROBE_TABLE}` "
                "WHERE `suggestion_id` = %s",
                (suggestionId,),
            )
            rows = [
                {"id": row[0], "suggestion_id": row[1], "status": row[2]}
                for row in cursor.fetchall()
            ]
    finally:
        connection.close()
    return {"code": 200, "message": "ok", "result": rows}


_MOCK_CONFIGS = [
    ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.yaml"),
    ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.test_api.yaml"),
]
_registered_paths: set[str] = set()
for _config_index, _config in enumerate(_MOCK_CONFIGS):
    for _suggestion_type in (_config.raw.get("api", {}).get("endpoints") or {}):
        
        
        path = _config.api_endpoint(_suggestion_type)
        if not path or path == "/" or path in _registered_paths:
            continue
        _registered_paths.add(path)
        app.add_api_route(
            path,
            _write_probe,
            methods=["POST"],
            name=f"mock_{_config_index}_{_suggestion_type}",
        )


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=5599)
