from __future__ import annotations

from dataclasses import dataclass

from .errors import ErrorCode, ToolError
from .repository import DataStore, norm_id

VALID_ROLES = frozenset({"teen", "parent", "coach"})


@dataclass(frozen=True)
class Caller:
    """Authenticated caller identity resolved from the request envelope."""

    caller_id: str
    role: str


def resolve_caller(caller_id: object, role: object, store: DataStore) -> Caller:
    """Validate role and verify that caller_id exists for that role."""
    if not isinstance(role, str) or not role.strip():
        raise ToolError(ErrorCode.INVALID_REQUEST, "role must be a non-empty string.")
    if not isinstance(caller_id, str) or not caller_id.strip():
        raise ToolError(ErrorCode.INVALID_REQUEST, "caller_id must be a non-empty string.")

    normalized_role = role.strip().lower()
    if normalized_role not in VALID_ROLES:
        raise ToolError(
            ErrorCode.FORBIDDEN,
            f"Unsupported role {role!r}; allowed roles are teen, parent, coach.",
        )

    cid = norm_id(caller_id)
    if normalized_role == "teen" and cid in store.students:
        return Caller(caller_id=cid, role=normalized_role)
    if normalized_role == "parent" and cid in store.parents:
        return Caller(caller_id=cid, role=normalized_role)
    if normalized_role == "coach" and cid in store.coaches:
        return Caller(caller_id=cid, role=normalized_role)

    raise ToolError(
        ErrorCode.FORBIDDEN,
        f"Caller {caller_id!r} is not recognized for role {normalized_role!r}.",
    )


def get_accessible_student_ids(caller: Caller, store: DataStore) -> set[str]:
    """Return the exact set of student IDs the caller is permitted to view or act for."""
    if caller.role == "teen":
        return {caller.caller_id}
    if caller.role == "parent":
        parent = store.parents[caller.caller_id]
        return {sid for sid in parent["student_ids"] if sid in store.students}
    coach = store.coaches[caller.caller_id]
    return {sid for sid in coach["student_ids"] if sid in store.students}


def authorize_student_access(caller: Caller, raw_student_id: object, store: DataStore) -> str:
    """Validate student_id and enforce caller authorization before any data lookup."""
    if not isinstance(raw_student_id, str) or not raw_student_id.strip():
        raise ToolError(ErrorCode.INVALID_REQUEST, "student_id must be a non-empty string.")

    sid = norm_id(raw_student_id)
    if sid not in store.students:
        raise ToolError(ErrorCode.NOT_FOUND, f"Student {raw_student_id!r} does not exist.")

    if sid not in get_accessible_student_ids(caller, store):
        raise ToolError(
            ErrorCode.FORBIDDEN,
            f"Caller {caller.caller_id} ({caller.role}) is not authorized to access {sid}.",
        )
    return sid
