from __future__ import annotations

import copy
from typing import Any

from ..auth import Caller, authorize_student_access, get_accessible_student_ids
from ..datetime_utils import parse_strict_iso_date
from ..errors import ErrorCode, ToolError
from ..repository import DataStore
from ..schemas import optional_str, validate_args

_LIST_STUDENTS_ALLOWED = frozenset({"name"})
_ROADMAP_ALLOWED = frozenset({"student_id"})
_PROGRESS_ALLOWED = frozenset({"student_id", "from", "to"})
_PENDING_MARKERS = (
    "still pending",
    "pending",
    "not submitted",
    "not started",
    "incomplete",
    "not done",
)


def _detect_roadmap_warnings(
    roadmap: dict[str, Any],
    store: DataStore,
) -> list[str]:
    """Flag milestones marked done when a newer progress log indicates they are incomplete."""
    sid = roadmap["student_id"]
    roadmap_updated = str(roadmap["updated_at"])
    newer_logs = [
        entry
        for entry in store.progress_logs
        if entry["student_id"] == sid and entry["date"] > roadmap_updated
    ]
    if not newer_logs:
        return []

    warnings: list[str] = []
    for goal in roadmap.get("goals", []):
        for milestone in goal.get("milestones", []):
            if str(milestone.get("status", "")).lower() != "done":
                continue
            title = str(milestone.get("title", "")).strip()
            title_lower = title.lower()
            if not title_lower:
                continue
            for entry in newer_logs:
                text_lower = str(entry.get("text", "")).lower()
                if title_lower in text_lower and any(m in text_lower for m in _PENDING_MARKERS):
                    warnings.append(
                        f"Milestone '{title}' ({milestone['milestone_id']}) is marked 'done' "
                        f"on the roadmap (updated {roadmap_updated}), but progress log "
                        f"{entry['log_id']} ({entry['date']}) states: {entry['text']}"
                    )
    return warnings


def list_students(caller: Caller, args: dict[str, Any], store: DataStore) -> dict[str, Any]:
    """Return students visible to the caller, optionally filtered by substring of name."""
    validate_args(args, allowed=_LIST_STUDENTS_ALLOWED)
    name_filter = optional_str(args, "name", max_length=100)
    needle = name_filter.lower() if name_filter is not None else None

    students: list[dict[str, Any]] = []
    for sid in sorted(get_accessible_student_ids(caller, store)):
        student = store.students[sid]
        display_name = student["name"]
        if needle is not None and needle not in display_name.lower():
            continue
        students.append(
            {
                "student_id": sid,
                "name": display_name,
                "grade": student["grade"],
                "coach_id": student["coach_id"],
                "status": student["status"],
            }
        )
    return {"students": students}


def get_roadmap(caller: Caller, args: dict[str, Any], store: DataStore) -> dict[str, Any]:
    """Return a student's goals and milestones if authorized and present."""
    validate_args(args, allowed=_ROADMAP_ALLOWED, required=_ROADMAP_ALLOWED)
    sid = authorize_student_access(caller, args.get("student_id"), store)

    roadmap = store.roadmaps.get(sid)
    if roadmap is None:
        raise ToolError(
            ErrorCode.NOT_FOUND,
            f"No roadmap has been set up for student {sid} yet.",
        )

    result: dict[str, Any] = {
        "student_id": roadmap["student_id"],
        "updated_at": roadmap["updated_at"],
        "goals": copy.deepcopy(roadmap["goals"]),
    }
    warnings = _detect_roadmap_warnings(roadmap, store)
    if warnings:
        result["warnings"] = warnings
    return result


def get_progress(caller: Caller, args: dict[str, Any], store: DataStore) -> dict[str, Any]:
    """Return dated progress entries for a student within an optional inclusive date range."""
    validate_args(args, allowed=_PROGRESS_ALLOWED, required=frozenset({"student_id"}))
    sid = authorize_student_access(caller, args.get("student_id"), store)

    raw_from = optional_str(args, "from")
    raw_to = optional_str(args, "to")
    try:
        from_date = parse_strict_iso_date(raw_from) if raw_from is not None else None
        to_date = parse_strict_iso_date(raw_to) if raw_to is not None else None
    except ValueError as exc:
        raise ToolError(ErrorCode.INVALID_REQUEST, str(exc)) from None

    if from_date is not None and to_date is not None and from_date > to_date:
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            "'from' date must be on or before 'to' date.",
        )

    matched = [
        entry
        for entry in store.progress_logs
        if entry["student_id"] == sid
        and (from_date is None or entry["date_obj"] >= from_date)
        and (to_date is None or entry["date_obj"] <= to_date)
    ]
    matched.sort(key=lambda item: (item["date_obj"], item["log_id"]))

    return {
        "entries": [
            {
                "log_id": entry["log_id"],
                "student_id": entry["student_id"],
                "date": entry["date"],
                "text": entry["text"],
            }
            for entry in matched
        ]
    }
