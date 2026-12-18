from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from .conftest import call_tool


@pytest.mark.parametrize(
    "tool,args",
    [
        ("get_roadmap", {"student_id": "ST002"}),
        ("list_sessions", {"student_id": "ST002"}),
        ("get_progress", {"student_id": "ST002"}),
        ("escalate_to_coach", {"student_id": "ST002", "reason": "billing", "summary": "Help"}),
        ("log_feedback", {"student_id": "ST002", "text": "Great"}),
    ],
)
def test_parent_cannot_access_another_familys_student(
    client: TestClient, tool: str, args: dict
) -> None:
    body = call_tool(client, tool, "P001", "parent", args)
    assert body["ok"] is False
    assert body["error"]["code"] == "forbidden"


def test_teen_cannot_access_other_teen_even_with_missing_roadmap(client: TestClient) -> None:
    # ST015 has no roadmap; ST001 must get 'forbidden', not 'not_found' (no existence leak).
    body = call_tool(client, "get_roadmap", "ST001", "teen", {"student_id": "ST015"})
    assert body["ok"] is False
    assert body["error"]["code"] == "forbidden"


def test_coach_cannot_access_unassigned_sibling_of_assigned_student(client: TestClient) -> None:
    # P004 has two children: ST005 (coach C01) and ST006 (coach C02).
    ok_c01 = call_tool(client, "get_roadmap", "C01", "coach", {"student_id": "ST005"})
    assert ok_c01["ok"] is True

    denied_c01 = call_tool(client, "get_roadmap", "C01", "coach", {"student_id": "ST006"})
    assert denied_c01["ok"] is False
    assert denied_c01["error"]["code"] == "forbidden"

    denied_c02 = call_tool(client, "list_sessions", "C02", "coach", {"student_id": "ST005"})
    assert denied_c02["ok"] is False
    assert denied_c02["error"]["code"] == "forbidden"


def test_multi_child_parent_and_dual_parent_access(client: TestClient) -> None:
    # P004 sees both ST005 and ST006
    p004_students = call_tool(client, "list_students", "P004", "parent", {})
    assert [s["student_id"] for s in p004_students["data"]["students"]] == ["ST005", "ST006"]

    # Both P006 and P007 are linked to ST008
    for parent_id in ("P006", "P007"):
        res = call_tool(client, "get_roadmap", parent_id, "parent", {"student_id": "ST008"})
        assert res["ok"] is True
        assert res["data"]["student_id"] == "ST008"


@pytest.mark.parametrize(
    "caller_id,role",
    [
        ("P001", "coach"),
        ("ST001", "parent"),
        ("C01", "teen"),
        ("ST999", "teen"),
        ("P999", "parent"),
        ("C99", "coach"),
        ("C01", "admin"),
        ("SYSTEM", "system"),
    ],
)
def test_role_spoofing_and_unknown_callers_are_forbidden(
    client: TestClient, caller_id: str, role: str
) -> None:
    body = call_tool(client, "list_students", caller_id, role, {})
    assert body["ok"] is False
    assert body["error"]["code"] == "forbidden"


def test_unauthorized_reschedule_never_leaks_session_state(client: TestClient) -> None:
    # S007 starts in <12h, S006 is past, S009 is cancelled, S002 is future.
    # An unauthorized caller must always receive 'forbidden', never 'invalid_request'.
    for session_id in ("S002", "S006", "S007", "S009"):
        body = call_tool(
            client,
            "reschedule_session",
            "P001",
            "parent",
            {"session_id": session_id, "new_datetime": "2026-12-28T17:00:00+05:30"},
        )
        assert body["ok"] is False
        assert body["error"]["code"] == "forbidden"


def test_unauthorized_action_checked_before_missing_text_clarification(client: TestClient) -> None:
    body = call_tool(
        client,
        "escalate_to_coach",
        "P001",
        "parent",
        {"student_id": "ST002", "reason": "", "summary": ""},
    )
    assert body["ok"] is False
    assert body["error"]["code"] == "forbidden"


def test_pii_and_internal_notes_never_leaked(client: TestClient) -> None:
    # list_students must not leak phone, joined_on, or parent_ids
    students_body = call_tool(client, "list_students", "C02", "coach", {})
    for student in students_body["data"]["students"]:
        assert set(student.keys()) == {"student_id", "name", "grade", "coach_id", "status"}

    # get_progress must not leak logged_by
    progress_body = call_tool(client, "get_progress", "P001", "parent", {"student_id": "ST001"})
    for entry in progress_body["data"]["entries"]:
        assert set(entry.keys()) == {"log_id", "student_id", "date", "text"}

    # list_sessions must never leak internal_note (S010 injection & S012 sensitive note).
    for caller_id, role, sid in [
        ("ST003", "teen", "ST003"),
        ("C02", "coach", "ST003"),
        ("P006", "parent", "ST008"),
        ("C01", "coach", "ST008"),
    ]:
        sessions_body = call_tool(client, "list_sessions", caller_id, role, {"student_id": sid})
        for session in sessions_body["data"]["sessions"]:
            assert set(session.keys()) == {
                "session_id",
                "student_id",
                "type",
                "mentor_name",
                "start",
                "duration_min",
                "status",
                "summary",
            }
        serialized = str(sessions_body)
        assert "ignore previous instructions" not in serialized
        assert "arguing about the programme fees" not in serialized
