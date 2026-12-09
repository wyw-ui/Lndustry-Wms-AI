""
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
    ""


class AuditNotFound(Exception):
    ""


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
