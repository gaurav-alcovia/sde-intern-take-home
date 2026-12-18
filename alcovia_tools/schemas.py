from __future__ import annotations

from typing import Any

from .errors import ErrorCode, ToolError


def validate_args(
    args: dict[str, Any],
    *,
    allowed: frozenset[str],
    required: frozenset[str] = frozenset(),
) -> None:
    """Reject unknown keys and missing required arguments consistently."""
    unexpected = sorted(set(args.keys()) - allowed)
    if unexpected:
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            f"Unexpected argument(s): {', '.join(unexpected)}.",
        )
    missing = sorted(key for key in required if key not in args or args[key] is None)
    if missing:
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            f"Missing required argument(s): {', '.join(missing)}.",
        )


def require_non_empty_str(
    args: dict[str, Any],
    key: str,
    *,
    empty_error: ErrorCode = ErrorCode.INVALID_REQUEST,
    empty_message: str | None = None,
    max_length: int | None = None,
) -> str:
    """Extract a required string argument, rejecting non-strings, blanks, or oversize inputs."""
    if key not in args or args[key] is None:
        raise ToolError(empty_error, empty_message or f"{key} is required.")
    value = args[key]
    if not isinstance(value, str):
        raise ToolError(ErrorCode.INVALID_REQUEST, f"{key} must be a string.")
    cleaned = value.strip()
    if not cleaned:
        raise ToolError(empty_error, empty_message or f"{key} must not be empty.")
    if max_length is not None and len(cleaned) > max_length:
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            f"{key} exceeds maximum length of {max_length} characters.",
        )
    return cleaned


def optional_str(
    args: dict[str, Any],
    key: str,
    *,
    max_length: int | None = None,
) -> str | None:
    """Extract an optional string argument, returning None if omitted or empty."""
    if key not in args or args[key] is None:
        return None
    value = args[key]
    if not isinstance(value, str):
        raise ToolError(ErrorCode.INVALID_REQUEST, f"{key} must be a string.")
    cleaned = value.strip()
    if not cleaned:
        return None
    if max_length is not None and len(cleaned) > max_length:
        raise ToolError(
            ErrorCode.INVALID_REQUEST,
            f"{key} exceeds maximum length of {max_length} characters.",
        )
    return cleaned
