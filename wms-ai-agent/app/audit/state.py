""
from __future__ import annotations

PENDING = "pending"
APPROVED = "approved"
REJECTED = "rejected"
EXECUTED = "executed"
FAILED = "failed"
ROLLED_BACK = "rolled_back"
CANCELLED = "cancelled"

# cancelled = 审批后未执行，撤销审批；rolled_back = 已执行后按快照回滚。
# 两者业务含义不同，不能共用一个终态。
ALLOWED_TRANSITIONS: dict[str, dict[str, str]] = {
    PENDING: {"approve": APPROVED, "reject": REJECTED, "cancel": CANCELLED},
    APPROVED: {"execute": EXECUTED, "fail": FAILED, "cancel": CANCELLED},
    REJECTED: {},
    EXECUTED: {"rollback": ROLLED_BACK},
    # 失败后必须重新人工审批，第一次批准不能永久有效。
    FAILED: {"retry": PENDING, "rollback": ROLLED_BACK},
    ROLLED_BACK: {},
    CANCELLED: {},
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
