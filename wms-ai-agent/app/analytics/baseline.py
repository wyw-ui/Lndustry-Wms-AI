"""ROI 执行前后成对基线存储。

真实执行基线必须由业务在审批执行前后登记（source=real_execution）；
仿真产生的基线只能标 source=simulation，不能冒充真实收益。
"""
from __future__ import annotations

import os
from decimal import Decimal
from typing import Any

import pymysql
from pymysql.cursors import DictCursor


class BaselineStore:
    TABLE = "ai_roi_baseline"

    def __init__(self, database: str | None = None) -> None:
        self.database = database or os.environ.get("AUDIT_DATABASE", "wms_ai_audit")

    def _connect(self) -> pymysql.connections.Connection:
        return pymysql.connect(
            host=os.environ["DB_HOST"],
            port=int(os.environ["DB_PORT"]),
            user=os.environ["DB_ROOT_USER"],
            password=os.environ["DB_ROOT_PASSWORD"],
            database=self.database,
            charset="utf8mb4",
            autocommit=True,
            cursorclass=DictCursor,
        )

    def initialize(self) -> None:
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""CREATE TABLE IF NOT EXISTS `{self.TABLE}` (
                        `id` BIGINT NOT NULL AUTO_INCREMENT,
                        `metric` VARCHAR(64) NOT NULL,
                        `before_value` DECIMAL(18,4) NOT NULL,
                        `after_value` DECIMAL(18,4) NOT NULL,
                        `unit` VARCHAR(32) NOT NULL DEFAULT '',
                        `source` VARCHAR(32) NOT NULL,
                        `biz_no` VARCHAR(128) NOT NULL DEFAULT '',
                        `note` TEXT NULL,
                        `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (`id`),
                        KEY `idx_metric_source` (`metric`, `source`)
                    ) DEFAULT CHARSET=utf8mb4"""
                )
        finally:
            connection.close()

    def add(
        self,
        metric: str,
        before_value: Any,
        after_value: Any,
        source: str,
        unit: str = "",
        biz_no: str = "",
        note: str = "",
    ) -> int:
        before = Decimal(str(before_value))
        after = Decimal(str(after_value))
        if before <= 0:
            raise ValueError("执行前基线必须大于 0（节省率需要分母）")
        if source not in {"real_execution", "simulation", "manual"}:
            raise ValueError("source 只能是 real_execution / simulation / manual")
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"INSERT INTO `{self.TABLE}` "
                    "(`metric`,`before_value`,`after_value`,`unit`,`source`,`biz_no`,`note`) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (str(metric), str(before), str(after), str(unit), str(source), str(biz_no), str(note)),
                )
                return int(cursor.lastrowid)
        finally:
            connection.close()

    def list(self, limit: int = 500) -> list[dict[str, Any]]:
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT * FROM `{self.TABLE}` ORDER BY `created_at` DESC, `id` DESC LIMIT %s",
                    (max(1, min(int(limit), 2000)),),
                )
                return list(cursor.fetchall() or [])
        finally:
            connection.close()

    def pairs(self) -> list[dict[str, Any]]:
        """只取可用于节省率计算的成对记录（before > 0）。"""
        rows = self.list(2000)
        return [
            row for row in rows
            if Decimal(str(row.get("before_value") or 0)) > 0
        ]
