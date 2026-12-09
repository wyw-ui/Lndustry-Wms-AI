"""审批状态机：纯逻辑，不接触任何数据源。"""
from __future__ import annotations

PENDING = "pending"
APPROVED = "approved"
REJECTED = "rejected"
EXECUTED = "executed"
FAILED = "failed"

ALLOWED_TRANSITIONS: dict[str, dict[str, str]] = {
    PENDING: {"approve": APPROVED, "reject": REJECTED},
    APPROVED: {"execute": EXECUTED, "fail": FAILED},
    REJECTED: {},
    EXECUTED: {},
    FAILED: {},
}


class AuditConflict(Exception):
    """状态不允许该动作：重复审批、拒绝后再审批、重复执行等。"""


class AuditNotFound(Exception):
    """建议不存在。"""


def transition(status: str, action: str) -> str:
    next_status = ALLOWED_TRANSITIONS.get(status, {}).get(action)
    if next_status is None:
        raise AuditConflict(
            f"状态冲突：当前状态 {status!r} 不允许动作 {action!r}"
        )
    return next_status


def assert_known_status(status: str, statuses: tuple[str, ...]) -> None:
    if status not in statuses:
        raise ValueError(f"未知状态 {status!r}，允许值: {', '.join(statuses)}")
