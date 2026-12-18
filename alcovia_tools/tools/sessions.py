from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from ..auth import Caller, authorize_student_access
from ..datetime_utils import MissingTimezoneError, format_ist, is_winter_break, parse_iso_datetime
from ..errors import ErrorCode, ToolError
from ..repository import DataStore, norm_id
from ..schemas import optional_str, require_non_empty_str, validate_args

_LIST_SESSIONS_ALLOWED = frozenset({"student_id", "status"})
_RESCHEDULE_ALLOWED = frozenset({"session_id", "new_datetime"})
_INACTIVE_STATUSES = frozenset({"cancelled", "completed", "no_show"})
_VALID_STATUS_FILTERS = frozenset({"upcoming", "past"})

RESCHEDULE_MIN_NOTICE = timedelta(hours=12)
MAX_RESCHEDULES_PER_MONTH = 3


def serialize_session(session: dict[str, Any]) -> dict[str, Any]:
    """Project a session record to family-safe public fields only."""
    raw_summary = session.get("summary_for_family")
    summary = raw_summary.strip() if isinstance(raw_summary, str) and raw_summary.strip() else None
    return {
        "session_id": session["session_id"],
        "student_id": session["student_id"],
        "type": session["type"],
        "mentor_name": session["mentor_name"],
        "start": session["start"],
        "duration_min": session["duration_min"],
        "status": session["status"],
        "summary": summary,
    }


def classify_session(session: dict[str, Any], now: datetime) -> str:
    """Bucket a session into 'upcoming', 'past', or 'inactive_future' using time and status."""
    start_dt: datetime = session["start_dt"]
    status = str(session.get("status", "")).strip().lower()
    if status in _INACTIVE_STATUSES:
        return "past" if start_dt < now else "inactive_future"
    return "upcoming" if start_dt >= now else "past"


def list_sessions(caller: Caller, args: dict[str, Any], store: DataStore) -> dict[str, Any]:
    """List sessions for an authorized student, sorted earliest first."""
    validate_args(args, allowed=_LIST_SESSIONS_ALLOWED, required=frozenset({"student_id"}))
    sid = authorize_student_access(caller, args.get("student_id"), store)

    status_filter = optional_str(args, "status")
    if status_filter is not None and status_filter not in _VALID_STATUS_FILTERS:
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            "status must be 'upcoming', 'past', or omitted.",
        )

    with store.lock:
        rows = [s for s in store.sessions if s["student_id"] == sid]
        if status_filter is not None:
            rows = [s for s in rows if classify_session(s, store.now) == status_filter]
        rows.sort(key=lambda item: (item["start_dt"], item["session_id"]))
        return {"sessions": [serialize_session(row) for row in rows]}


def reschedule_session(
    caller: Caller,
    args: dict[str, Any],
    store: DataStore,
) -> dict[str, Any]:
    """Reschedule an upcoming session while enforcing notice, break, and conflict policies."""
    validate_args(args, allowed=_RESCHEDULE_ALLOWED, required=_RESCHEDULE_ALLOWED)
    session_id = norm_id(require_non_empty_str(args, "session_id"))
    new_raw = require_non_empty_str(args, "new_datetime")

    with store.lock:
        session = store.sessions_by_id.get(session_id)
        if session is None:
            raise ToolError(ErrorCode.NOT_FOUND, f"Session {session_id} does not exist.")

        # Always check caller authorization before revealing session state or timing details.
        sid = authorize_student_access(caller, session["student_id"], store)

        status = str(session.get("status", "")).strip().lower()
        if status != "scheduled":
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                f"Session {session_id} has status '{status}' and cannot be rescheduled.",
            )

        now = store.now
        current_start: datetime = session["start_dt"]
        if current_start < now:
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                f"Session {session_id} is already in the past and cannot be rescheduled.",
            )

        if current_start - now < RESCHEDULE_MIN_NOTICE:
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                f"Session {session_id} starts in less than 12 hours; "
                "at least 12 hours' notice is required.",
            )

        used_this_month = store.get_monthly_reschedule_count(sid, now.year, now.month)
        if used_this_month >= MAX_RESCHEDULES_PER_MONTH:
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                f"Student {sid} has reached the monthly limit of "
                f"{MAX_RESCHEDULES_PER_MONTH} rescheduled sessions.",
            )

        try:
            new_dt = parse_iso_datetime(new_raw, require_timezone=True)
        except MissingTimezoneError:
            raise ToolError(
                ErrorCode.NEEDS_CLARIFICATION,
                "Please include a timezone offset in new_datetime "
                "(e.g. '2026-12-28T17:30:00+05:30').",
            ) from None
        except ValueError as exc:
            raise ToolError(ErrorCode.INVALID_REQUEST, str(exc)) from None

        if new_dt <= now:
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                "new_datetime must be strictly in the future.",
            )

        if is_winter_break(new_dt):
            raise ToolError(
                ErrorCode.INVALID_REQUEST,
                "Cannot reschedule onto 30 December to 3 January; "
                "no sessions run during winter break.",
            )

        mentor_id = session.get("mentor_id")
        new_end = new_dt + timedelta(minutes=int(session["duration_min"]))
        for other in store.sessions:
            if other["session_id"] == session_id:
                continue
            if str(other.get("status", "")).strip().lower() != "scheduled":
                continue
            other_start: datetime = other["start_dt"]
            other_end = other_start + timedelta(minutes=int(other["duration_min"]))
            if not (new_dt < other_end and new_end > other_start):
                continue
            if other["student_id"] == sid:
                raise ToolError(
                    ErrorCode.INVALID_REQUEST,
                    f"Requested time conflicts with existing session {other['session_id']}.",
                )
            if mentor_id and other.get("mentor_id") == mentor_id:
                raise ToolError(
                    ErrorCode.INVALID_REQUEST,
                    "Requested time conflicts with the mentor's existing schedule.",
                )

        old_start = session["start"]
        session["start_dt"] = new_dt
        session["start"] = format_ist(new_dt)
        store.increment_monthly_reschedule_count(sid, now.year, now.month)

        store.record_action(
            caller_id=caller.caller_id,
            role=caller.role,
            tool="reschedule_session",
            args={"session_id": session_id, "new_datetime": new_raw},
            result={
                "session_id": session_id,
                "student_id": sid,
                "old_start": old_start,
                "new_start": session["start"],
            },
        )
        return {"session": serialize_session(session)}
