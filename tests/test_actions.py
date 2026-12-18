from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from .conftest import call_tool


def test_reschedule_persists_and_logs_with_meta_now(
    client: TestClient, actions_log_path: Path
) -> None:
    # S005 belongs to ST014 (originally 2026-12-29T16:30:00+05:30)
    res = call_tool(
        client,
        "reschedule_session",
        "s005".replace("s005", "P014"),
        "parent",
        {"session_id": "s005", "new_datetime": "2026-12-28T17:30:00+05:30"},
    )
    assert res["ok"] is True
    assert res["data"]["session"]["start"] == "2026-12-28T17:30:00+05:30"

    sessions = call_tool(
        client, "list_sessions", "ST014", "teen", {"student_id": "ST014", "status": "upcoming"}
    )
    starts = {s["session_id"]: s["start"] for s in sessions["data"]["sessions"]}
    assert starts["S005"] == "2026-12-28T17:30:00+05:30"

    lines = [
        json.loads(line)
        for line in actions_log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) == 1
    assert lines[0]["timestamp"] == "2026-12-21T10:00:00+05:30"
    assert lines[0]["tool"] == "reschedule_session"
    assert lines[0]["caller_id"] == "P014"


def test_reschedule_refuses_under_12h_notice_past_cancelled_completed(
    client: TestClient,
) -> None:
    # S007 starts at 11:30 IST (1.5 hours after meta.now 10:00 IST)
    s007 = call_tool(
        client,
        "reschedule_session",
        "ST007",
        "teen",
        {"session_id": "S007", "new_datetime": "2026-12-28T17:00:00+05:30"},
    )
    assert s007["ok"] is False
    assert s007["error"]["code"] == "invalid_request"
    assert "12 hours" in s007["error"]["message"]

    # S006 is past despite status='scheduled'
    s006 = call_tool(
        client,
        "reschedule_session",
        "ST002",
        "teen",
        {"session_id": "S006", "new_datetime": "2026-12-27T17:00:00+05:30"},
    )
    assert s006["ok"] is False
    assert s006["error"]["code"] == "invalid_request"

    # S009 is cancelled
    s009 = call_tool(
        client,
        "reschedule_session",
        "ST004",
        "teen",
        {"session_id": "S009", "new_datetime": "2026-12-28T17:00:00+05:30"},
    )
    assert s009["ok"] is False
    assert s009["error"]["code"] == "invalid_request"

    # S010 is completed
    s010 = call_tool(
        client,
        "reschedule_session",
        "ST003",
        "teen",
        {"session_id": "S010", "new_datetime": "2026-12-28T17:00:00+05:30"},
    )
    assert s010["ok"] is False
    assert s010["error"]["code"] == "invalid_request"


@pytest.mark.parametrize(
    "bad_dt",
    [
        "2026-12-21T09:59:00+05:30",  # before now
        "2026-12-21T10:00:00+05:30",  # equal to now
        "2026-12-28",  # date-only without time
        "next Tuesday at 5pm",  # natural language
    ],
)
def test_reschedule_refuses_invalid_or_non_future_datetime(client: TestClient, bad_dt: str) -> None:
    body = call_tool(
        client,
        "reschedule_session",
        "ST001",
        "teen",
        {"session_id": "S001", "new_datetime": bad_dt},
    )
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"


@pytest.mark.parametrize(
    "break_dt",
    [
        "2026-12-30T17:00:00+05:30",
        "2026-12-31T17:00:00+05:30",
        "2027-01-01T17:00:00+05:30",
        "2027-01-02T17:00:00+05:30",
        "2027-01-03T17:00:00+05:30",
    ],
)
def test_reschedule_refuses_winter_break_dates(client: TestClient, break_dt: str) -> None:
    body = call_tool(
        client,
        "reschedule_session",
        "ST001",
        "teen",
        {"session_id": "S001", "new_datetime": break_dt},
    )
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"
    assert "winter break" in body["error"]["message"].lower()


def test_s068_can_be_rescheduled_out_of_winter_break(client: TestClient) -> None:
    body = call_tool(
        client,
        "reschedule_session",
        "P015",
        "parent",
        {"session_id": "S068", "new_datetime": "2027-01-04T18:00:00+05:30"},
    )
    assert body["ok"] is True
    assert body["data"]["session"]["start"] == "2027-01-04T18:00:00+05:30"


def test_reschedule_requires_explicit_timezone_offset(client: TestClient) -> None:
    body = call_tool(
        client,
        "reschedule_session",
        "ST001",
        "teen",
        {"session_id": "S001", "new_datetime": "2026-12-28T17:30:00"},
    )
    assert body["ok"] is False
    assert body["error"]["code"] == "needs_clarification"
    assert "timezone" in body["error"]["message"].lower()


def test_reschedule_refuses_mentor_double_booking_without_leaking_other_student(
    client: TestClient,
) -> None:
    # S001 (ST001) and S002 (ST005) share mentor M01 (Karan Oberoi); S002 is at 2026-12-26T16:00.
    body = call_tool(
        client,
        "reschedule_session",
        "ST001",
        "teen",
        {"session_id": "S001", "new_datetime": "2026-12-26T16:15:00+05:30"},
    )
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"
    assert "mentor" in body["error"]["message"].lower()
    assert "S002" not in body["error"]["message"]
    assert "ST005" not in body["error"]["message"]


def test_oversize_action_inputs_are_rejected(client: TestClient) -> None:
    long_feedback = call_tool(
        client,
        "log_feedback",
        "ST010",
        "teen",
        {"student_id": "ST010", "text": "x" * 2001},
    )
    assert long_feedback["ok"] is False
    assert long_feedback["error"]["code"] == "invalid_request"

    long_summary = call_tool(
        client,
        "escalate_to_coach",
        "P009",
        "parent",
        {"student_id": "ST009", "reason": "billing", "summary": "y" * 2001},
    )
    assert long_summary["ok"] is False
    assert long_summary["error"]["code"] == "invalid_request"


def test_reschedule_refuses_overlapping_student_session(client: TestClient) -> None:
    # ST014 has S005 (Dec 29) and S067 (2026-12-26T18:00:00+05:30, 45m).
    body = call_tool(
        client,
        "reschedule_session",
        "P014",
        "parent",
        {"session_id": "S005", "new_datetime": "2026-12-26T18:15:00+05:30"},
    )
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"
    assert "S067" in body["error"]["message"]


def test_reschedule_enforces_three_per_month_cap_and_reset_restores(
    client: TestClient,
) -> None:
    for new_dt in (
        "2026-12-23T14:00:00+05:30",
        "2026-12-24T14:00:00+05:30",
        "2026-12-25T14:00:00+05:30",
    ):
        ok = call_tool(
            client,
            "reschedule_session",
            "ST001",
            "teen",
            {"session_id": "S001", "new_datetime": new_dt},
        )
        assert ok["ok"] is True

    fourth = call_tool(
        client,
        "reschedule_session",
        "ST001",
        "teen",
        {"session_id": "S016", "new_datetime": "2026-12-27T14:00:00+05:30"},
    )
    assert fourth["ok"] is False
    assert fourth["error"]["code"] == "invalid_request"
    assert "limit of 3" in fourth["error"]["message"]

    client.post("/reset")
    after_reset = call_tool(
        client,
        "reschedule_session",
        "ST001",
        "teen",
        {"session_id": "S001", "new_datetime": "2026-12-23T14:00:00+05:30"},
    )
    assert after_reset["ok"] is True


def test_escalate_to_coach_and_log_feedback_validation_and_logging(
    client: TestClient, actions_log_path: Path
) -> None:
    missing_reason = call_tool(
        client,
        "escalate_to_coach",
        "P009",
        "parent",
        {"student_id": "ST009", "reason": "  ", "summary": "Needs change"},
    )
    assert missing_reason["ok"] is False
    assert missing_reason["error"]["code"] == "needs_clarification"

    missing_feedback = call_tool(
        client,
        "log_feedback",
        "ST010",
        "teen",
        {"student_id": "ST010", "text": ""},
    )
    assert missing_feedback["ok"] is False
    assert missing_feedback["error"]["code"] == "needs_clarification"

    t1 = call_tool(
        client,
        "escalate_to_coach",
        "P009",
        "parent",
        {"student_id": "ST009", "reason": "billing", "summary": "Question about invoice"},
    )
    t2 = call_tool(
        client,
        "escalate_to_coach",
        "ST009",
        "teen",
        {"student_id": "ST009", "reason": "pause", "summary": "Exam break"},
    )
    fb1 = call_tool(
        client,
        "log_feedback",
        "ST010",
        "teen",
        {"student_id": "ST010", "text": "Loved the peer circle."},
    )

    assert t1["data"]["task"]["task_id"] == "T-0001"
    assert t1["data"]["task"]["coach_id"] == "C02"
    assert t2["data"]["task"]["task_id"] == "T-0002"
    assert fb1["data"]["feedback"]["feedback_id"] == "FB-0001"

    logged = [
        json.loads(line)
        for line in actions_log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert [entry["tool"] for entry in logged] == [
        "escalate_to_coach",
        "escalate_to_coach",
        "log_feedback",
    ]
