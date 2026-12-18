from __future__ import annotations

from enum import StrEnum


class ErrorCode(StrEnum):
    """Supported tool error codes defined by the service contract."""

    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    INVALID_REQUEST = "invalid_request"
    NEEDS_CLARIFICATION = "needs_clarification"


class ToolError(Exception):
    """Domain error translated into the standard {ok: false, error: ...} envelope."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
