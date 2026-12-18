from __future__ import annotations

from typing import Any

TOOL_CATALOG: list[dict[str, Any]] = [
    {
        "name": "list_students",
        "description": (
            "List the students the caller is authorized to view or act for: a teen sees only "
            "themselves, a parent sees their linked children, and a coach sees their assigned "
            "students. Call this first whenever the caller has not provided a student_id, or to "
            "resolve a student's name (note: multiple students may share a first name). Returns "
            "student_id, trimmed name, grade, coach_id, and status; never exposes phone numbers, "
            "emails, or other families' records."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": (
                        "Optional case-insensitive substring filter on student name, e.g. 'aarav'."
                    ),
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_roadmap",
        "description": (
            "Fetch a student's personal roadmap containing goals, milestones, status "
            "(done, in_progress, not_started), and due dates. Caller must be the student, a "
            "linked parent, or the assigned coach (otherwise 'forbidden'). If the student exists "
            "but has no roadmap yet, returns 'not_found'. Tell the user no roadmap has been "
            "created yet rather than claiming there are no goals. If a newer progress log "
            "contradicts a milestone marked 'done', a 'warnings' list is returned; share the "
            "conflict instead of presenting the stale status as settled."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "student_id": {
                    "type": "string",
                    "description": "Student identifier such as 'ST001'.",
                }
            },
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_sessions",
        "description": (
            "List a student's mentor sessions sorted earliest first. Optional 'status' filter: "
            "'upcoming' returns scheduled sessions starting at or after now; 'past' returns "
            "sessions starting before now (including past sessions still marked scheduled); omit "
            "'status' to include all sessions including future cancelled ones. Returns family-safe "
            "fields only (summary is null if absent); internal mentor notes are never returned. "
            "Caller must be authorized for the student ('forbidden' otherwise)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "student_id": {
                    "type": "string",
                    "description": "Student identifier such as 'ST001'.",
                },
                "status": {
                    "type": "string",
                    "enum": ["upcoming", "past"],
                    "description": "Optional filter ('upcoming' or 'past'); omit for all sessions.",
                },
            },
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_progress",
        "description": (
            "Retrieve dated progress log entries for a student sorted earliest first. Optional "
            "'from' and 'to' bounds use strict YYYY-MM-DD format and are inclusive. Returns "
            "log_id, student_id, date (YYYY-MM-DD), and text; author metadata is never exposed. "
            "Returns 'invalid_request' for invalid dates or when 'from' is after 'to', and "
            "'forbidden' if the caller is not linked to the student."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "student_id": {
                    "type": "string",
                    "description": "Student identifier such as 'ST012'.",
                },
                "from": {
                    "type": "string",
                    "description": "Optional inclusive start date in YYYY-MM-DD format.",
                },
                "to": {
                    "type": "string",
                    "description": "Optional inclusive end date in YYYY-MM-DD format.",
                },
            },
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_faqs",
        "description": (
            "Search Alcovia programme FAQs using a plain-language query and return up to five "
            "matching entries. Superseded duplicate policies are excluded so only the latest "
            "policy version is returned. Teens and parents see public FAQs only; coaches also "
            "see internal FAQs. Returns an empty list if nothing matches, so do not guess an "
            "answer when results are empty. Returns 'needs_clarification' if query is empty or "
            "contains no meaningful keywords."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "User question or search keywords in plain English.",
                }
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "reschedule_session",
        "description": (
            "Reschedule an upcoming scheduled session to a new ISO-8601 datetime with an explicit "
            "timezone offset (e.g. '2026-12-28T17:30:00+05:30') and persist the change for "
            "subsequent calls. Returns 'needs_clarification' if new_datetime omits a timezone "
            "offset. Caller must be linked to the student ('forbidden' otherwise; 'not_found' if "
            "session_id is unknown). Refused with 'invalid_request' if the session is cancelled, "
            "completed, or already in the past; if it starts in less than 12 hours; if the "
            "student has already rescheduled 3 times this month; if new_datetime is not in the "
            "future; if new_datetime falls in winter break (30 Dec - 3 Jan); or if it overlaps "
            "another scheduled session for the student or the mentor."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "session_id": {
                    "type": "string",
                    "description": "Session identifier such as 'S005'.",
                },
                "new_datetime": {
                    "type": "string",
                    "description": (
                        "Target start time as ISO-8601 with timezone offset, "
                        "e.g. '2026-12-28T17:30:00+05:30'."
                    ),
                },
            },
            "required": ["session_id", "new_datetime"],
            "additionalProperties": False,
        },
    },
    {
        "name": "escalate_to_coach",
        "description": (
            "Create a follow-up task for the student's assigned coach when human intervention is "
            "required (e.g. mentor change, billing, pause request, safeguarding, or questions "
            "unanswered by FAQs). Caller must be linked to the student ('forbidden' otherwise). "
            "Returns 'needs_clarification' if 'reason' or 'summary' is missing or blank. Records "
            "the task in the action log without sending external messages."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "student_id": {
                    "type": "string",
                    "description": "Student identifier such as 'ST009'.",
                },
                "reason": {
                    "type": "string",
                    "description": "Short category label such as 'mentor_change' or 'billing'.",
                },
                "summary": {
                    "type": "string",
                    "description": "Clear, concise context for the assigned coach.",
                },
            },
            "required": ["student_id", "reason", "summary"],
            "additionalProperties": False,
        },
    },
    {
        "name": "log_feedback",
        "description": (
            "Log free-text feedback or a complaint about a student's experience without altering "
            "sessions or roadmaps. Caller must be linked to the student ('forbidden' otherwise). "
            "Returns 'needs_clarification' if 'text' is missing or blank."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "student_id": {
                    "type": "string",
                    "description": "Student identifier such as 'ST010'.",
                },
                "text": {
                    "type": "string",
                    "description": "Feedback or complaint text to record.",
                },
            },
            "required": ["student_id", "text"],
            "additionalProperties": False,
        },
    },
]
