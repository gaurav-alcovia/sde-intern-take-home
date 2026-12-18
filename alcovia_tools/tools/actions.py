from __future__ import annotations

from typing import Any

from ..auth import Caller, authorize_student_access
from ..errors import ErrorCode
from ..repository import DataStore
from ..schemas import require_non_empty_str, validate_args

_ESCALATE_ALLOWED = frozenset({"student_id", "reason", "summary"})
_FEEDBACK_ALLOWED = frozenset({"student_id", "text"})
MAX_REASON_LENGTH = 100
MAX_TEXT_LENGTH = 2000


def escalate_to_coach(
    caller: Caller,
    args: dict[str, Any],
    store: DataStore,
) -> dict[str, Any]:
    """Create a follow-up task for the student's assigned coach and log the action."""
    validate_args(args, allowed=_ESCALATE_ALLOWED, required=frozenset({"student_id"}))
    sid = authorize_student_access(caller, args.get("student_id"), store)

    reason = require_non_empty_str(
        args,
        "reason",
        empty_error=ErrorCode.NEEDS_CLARIFICATION,
        empty_message="A short 'reason' is required to escalate to the coach.",
        max_length=MAX_REASON_LENGTH,
    )
    summary = require_non_empty_str(
        args,
        "summary",
        empty_error=ErrorCode.NEEDS_CLARIFICATION,
        empty_message="A 'summary' explaining what the coach needs to handle is required.",
        max_length=MAX_TEXT_LENGTH,
    )

    coach_id = store.students[sid]["coach_id"]
    task_id = store.next_task_id()

    store.record_action(
        caller_id=caller.caller_id,
        role=caller.role,
        tool="escalate_to_coach",
        args={"student_id": sid, "reason": reason, "summary": summary},
        result={"task_id": task_id, "coach_id": coach_id},
    )

    return {
        "task": {
            "task_id": task_id,
            "student_id": sid,
            "coach_id": coach_id,
            "reason": reason,
        }
    }


def log_feedback(
    caller: Caller,
    args: dict[str, Any],
    store: DataStore,
) -> dict[str, Any]:
    """Record free-text feedback or a complaint for an authorized student."""
    validate_args(args, allowed=_FEEDBACK_ALLOWED, required=frozenset({"student_id"}))
    sid = authorize_student_access(caller, args.get("student_id"), store)

    text = require_non_empty_str(
        args,
        "text",
        empty_error=ErrorCode.NEEDS_CLARIFICATION,
        empty_message="Feedback 'text' is required.",
        max_length=MAX_TEXT_LENGTH,
    )

    feedback_id = store.next_feedback_id()

    store.record_action(
        caller_id=caller.caller_id,
        role=caller.role,
        tool="log_feedback",
        args={"student_id": sid, "text": text},
        result={"feedback_id": feedback_id},
    )

    return {
        "feedback": {
            "feedback_id": feedback_id,
            "student_id": sid,
        }
    }
