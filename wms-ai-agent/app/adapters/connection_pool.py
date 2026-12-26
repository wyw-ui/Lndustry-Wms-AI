"""轻量 MySQL 连接池（基于 pymysql，无额外依赖）。

背景：原 sql_adapter 每次 _fetchall 都新建 TCP 连接，16 并发信号量只是限流，
一次复杂问答触发多次查询，握手开销明显。本池按连接参数 fingerprint 分池，
复用空闲连接，超时/断连自动重建，保留慢查询日志与并发上限语义。

配置：
  WMS_SQL_POOL_ENABLED=true（默认）
  WMS_SQL_POOL_MAX_SIZE=16（每池最大空闲连接）
  WMS_SQL_POOL_MAX_LIFETIME=1800（连接最大存活秒数）
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Any, Mapping

import pymysql

logger = logging.getLogger(__name__)

_POOL_MAX_SIZE = max(1, int(__import__("os").environ.get("WMS_SQL_POOL_MAX_SIZE", "16")))
_POOL_MAX_LIFETIME = max(60, int(__import__("os").environ.get("WMS_SQL_POOL_MAX_LIFETIME", "1800")))
_POOL_ENABLED = __import__("os").environ.get("WMS_SQL_POOL_ENABLED", "true").strip().lower() not in {
    "0", "false", "no", "off"
}


def _fingerprint(kwargs: Mapping[str, Any]) -> str:
    keys = ("host", "port", "user", "database", "charset")
    return "|".join(f"{key}={kwargs.get(key)}" for key in keys)


class _Pool:
    def __init__(self, kwargs: dict[str, Any]) -> None:
        self.kwargs = dict(kwargs)
        self._idle: queue.Queue[tuple[pymysql.connections.Connection, float]] = queue.Queue(maxsize=_POOL_MAX_SIZE)
        self._created = 0
        self._lock = threading.Lock()

    def _new_connection(self) -> pymysql.connections.Connection:
        return pymysql.connect(**self.kwargs)

    def acquire(self) -> pymysql.connections.Connection:
        while True:
            try:
                connection, created_at = self._idle.get_nowait()
            except queue.Empty:
                with self._lock:
                    self._created += 1
                return self._new_connection()
            if time.time() - created_at > _POOL_MAX_LIFETIME:
                try:
                    connection.close()
                except Exception:  # noqa: BLE001
                    pass
                continue
            try:
                if not hasattr(connection, "ping"):
                    raise AttributeError("连接对象缺少 ping，不是有效的 pymysql 连接")
                connection.ping()
                return connection
            except Exception:  # noqa: BLE001
                try:
                    connection.close()
                except Exception:  # noqa: BLE001
                    pass
                continue

    def release(self, connection: pymysql.connections.Connection) -> None:
        # 归还前做轻量有效性检查；无效连接直接关闭，避免下次 acquire 拿到坏连接。
        try:
            if not hasattr(connection, "ping"):
                raise AttributeError("连接对象缺少 ping")
            connection.ping()
        except Exception:  # noqa: BLE001
            try:
                connection.close()
            except Exception:  # noqa: BLE001
                pass
            return
        try:
            self._idle.put_nowait((connection, time.time()))
        except queue.Full:
            try:
                connection.close()
            except Exception:  # noqa: BLE001
                pass

    def close_all(self) -> None:
        while True:
            try:
                connection, _ = self._idle.get_nowait()
            except queue.Empty:
                break
            try:
                connection.close()
            except Exception:  # noqa: BLE001
                pass


_POOLS: dict[str, _Pool] = {}
_GUARD = threading.Lock()


def pool_for(kwargs: Mapping[str, Any]) -> _Pool | None:
    if not _POOL_ENABLED:
        return None
    key = _fingerprint(kwargs)
    with _GUARD:
        pool = _POOLS.get(key)
        if pool is None:
            pool = _Pool(dict(kwargs))
            _POOLS[key] = pool
        return pool


def close_all_pools() -> None:
    with _GUARD:
        pools = list(_POOLS.values())
        _POOLS.clear()
    for pool in pools:
        pool.close_all()
