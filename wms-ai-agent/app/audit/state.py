from __future__ import annotations

PENDING = "pending"
APPROVED = "approved"
EXECUTING = "executing"
REJECTED = "rejected"
EXECUTED = "executed"
FAILED = "failed"
ROLLED_BACK = "rolled_back"
CANCELLED = "cancelled"

# cancelled = 审批后未执行，撤销审批；rolled_back = 已执行后按快照回滚。
# 两者业务含义不同，不能共用一个终态。
# executing = 审批通过后已原子占位、正在调用业务后端；期间禁止 cancel，防止
# 业务已写入但状态被撤销导致执行结果丢失。
ALLOWED_TRANSITIONS: dict[str, dict[str, str]] = {
    PENDING: {"approve": APPROVED, "reject": REJECTED, "cancel": CANCELLED},
    APPROVED: {"execute": EXECUTED, "fail": FAILED, "cancel": CANCELLED, "claim": EXECUTING},
    EXECUTING: {"execute": EXECUTED, "fail": FAILED},
    REJECTED: {},
    EXECUTED: {"rollback": ROLLED_BACK},
    # 失败后必须重新人工审批，第一次批准不能永久有效。
    FAILED: {"retry": PENDING, "rollback": ROLLED_BACK},
    ROLLED_BACK: {},
    CANCELLED: {},
}


class AuditConflict(Exception):
    pass


class RetryExhausted(AuditConflict):
    """P3-12：失败重试超过上限或处于退避期，须转人工核查。"""


class AuditNotFound(Exception):
    pass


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
