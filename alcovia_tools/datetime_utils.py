from __future__ import annotations

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ISO_DATETIME_TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?")
_MESSY_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y")
_WINTER_BREAK_MONTH_DAYS = frozenset({(12, 30), (12, 31), (1, 1), (1, 2), (1, 3)})


class MissingTimezoneError(ValueError):
    """Raised when an ISO-8601 datetime string omits a timezone offset."""


def parse_iso_datetime(value: object, *, require_timezone: bool = False) -> datetime:
    """Parse an ISO-8601 datetime string (with time) and normalize it to IST."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("datetime must be a non-empty ISO-8601 string.")
    raw = value.strip()
    if not _ISO_DATETIME_TIME_RE.match(raw):
        raise ValueError("datetime must include date and time (e.g. 2026-12-28T17:30:00+05:30).")
    normalized = f"{raw[:-1]}+00:00" if raw.endswith(("Z", "z")) else raw
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        if require_timezone:
            raise MissingTimezoneError(
                "datetime must include a timezone offset (e.g. +05:30 or Z)."
            )
        dt = dt.replace(tzinfo=IST)
    return dt.astimezone(IST)


def format_ist(dt: datetime) -> str:
    """Format a datetime in IST with second precision."""
    return dt.astimezone(IST).isoformat(timespec="seconds")


def parse_strict_iso_date(value: object) -> date:
    """Parse a strict YYYY-MM-DD calendar date from API inputs."""
    if not isinstance(value, str):
        raise ValueError("date must be a YYYY-MM-DD string.")
    raw = value.strip()
    if not _ISO_DATE_RE.match(raw):
        raise ValueError(f"date {value!r} must use YYYY-MM-DD format.")
    return date.fromisoformat(raw)


def parse_messy_date(value: object) -> date:
    """Parse dataset dates that mix YYYY-MM-DD and DD/MM/YYYY formats."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"unsupported empty date: {value!r}")
    raw = value.strip()
    for fmt in _MESSY_DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unsupported date format: {value!r}")


def is_winter_break(dt: datetime) -> bool:
    """Return True if the IST date falls in the 30 Dec - 3 Jan winter break (FAQ F016)."""
    local_date = dt.astimezone(IST).date()
    return (local_date.month, local_date.day) in _WINTER_BREAK_MONTH_DAYS
