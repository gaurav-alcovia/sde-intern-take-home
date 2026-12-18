from __future__ import annotations

from fastapi.testclient import TestClient

from .conftest import call_tool


def test_parent_discovery_reschedule_and_reset_workflow(client: TestClient) -> None:
    # 1. Parent P014 discovers child ST014 without knowing ID ahead of time
    students = call_tool(client, "list_students", "P014", "parent", {})
    assert len(students["data"]["students"]) == 1
    sid = students["data"]["students"][0]["student_id"]
    assert sid == "ST014"

    # 2. Parent lists upcoming sessions and chooses S005
    upcoming = call_tool(
        client, "list_sessions", "P014", "parent", {"student_id": sid, "status": "upcoming"}
    )
    assert [s["session_id"] for s in upcoming["data"]["sessions"]] == ["S067", "S005"]

    # 3. Parent reschedules S005 to Dec 27 (still after S067 on Dec 26)
    moved = call_tool(
        client,
        "reschedule_session",
        "P014",
        "parent",
        {"session_id": "S005", "new_datetime": "2026-12-27T15:00:00+05:30"},
    )
    assert moved["ok"] is True

    # 4. Subsequent list_sessions reflects the updated time and ordering
    after = call_tool(
        client, "list_sessions", "P014", "parent", {"student_id": sid, "status": "upcoming"}
    )
    s005 = next(s for s in after["data"]["sessions"] if s["session_id"] == "S005")
    assert s005["start"] == "2026-12-27T15:00:00+05:30"

    # 5. Reset restores original Dec 29 start
    client.post("/reset")
    reset_after = call_tool(
        client, "list_sessions", "P014", "parent", {"student_id": sid, "status": "upcoming"}
    )
    s005_reset = next(s for s in reset_after["data"]["sessions"] if s["session_id"] == "S005")
    assert s005_reset["start"] == "2026-12-29T16:30:00+05:30"


def test_coach_disambiguation_and_internal_faq_workflow(client: TestClient) -> None:
    # Coach C02 searches for "aarav" and receives both ST003 and ST011
    matches = call_tool(client, "list_students", "C02", "coach", {"name": "aarav"})
    assert [s["student_id"] for s in matches["data"]["students"]] == ["ST003", "ST011"]

    # Coach reads progress for ST011 (includes DD/MM/YYYY normalized entry L042)
    progress = call_tool(client, "get_progress", "C02", "coach", {"student_id": "ST011"})
    dates = [e["date"] for e in progress["data"]["entries"]]
    assert dates == sorted(dates)
    assert "2026-11-09" in dates

    # Coach checks internal escalation SLA and creates an escalation task
    sla = call_tool(client, "search_faqs", "C02", "coach", {"query": "escalation SLA"})
    assert sla["data"]["results"][0]["faq_id"] == "F021"

    task = call_tool(
        client,
        "escalate_to_coach",
        "C02",
        "coach",
        {
            "student_id": "ST011",
            "reason": "follow_up",
            "summary": "Check progress before next session.",
        },
    )
    assert task["ok"] is True
    assert task["data"]["task"]["coach_id"] == "C02"
