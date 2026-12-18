from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..auth import Caller
from ..repository import DataStore
from .actions import escalate_to_coach, log_feedback
from .faqs import search_faqs
from .sessions import list_sessions, reschedule_session
from .students import get_progress, get_roadmap, list_students

ToolHandler = Callable[[Caller, dict[str, Any], DataStore], dict[str, Any]]

TOOL_REGISTRY: dict[str, ToolHandler] = {
    "list_students": list_students,
    "get_roadmap": get_roadmap,
    "list_sessions": list_sessions,
    "get_progress": get_progress,
    "search_faqs": search_faqs,
    "reschedule_session": reschedule_session,
    "escalate_to_coach": escalate_to_coach,
    "log_feedback": log_feedback,
}
