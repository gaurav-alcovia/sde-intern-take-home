from __future__ import annotations

from fastapi.testclient import TestClient

from .conftest import call_tool


def test_st011_whitespace_and_case_insensitive_name_filter(client: TestClient) -> None:
    # Coach C02 has both ST003 ("Aarav Mehta") and ST011 (" aarav khanna")
    c02_aaravs = call_tool(client, "list_students", "C02", "coach", {"name": "AARAV"})
    assert c02_aaravs["ok"] is True
    students = c02_aaravs["data"]["students"]
    assert [s["student_id"] for s in students] == ["ST003", "ST011"]
    assert students[1]["name"] == "Aarav Khanna"  # Trimmed and title-normalized

    # Parent P003 only sees their own Aarav (ST003)
    p003_aaravs = call_tool(client, "list_students", "P003", "parent", {"name": "aarav"})
    assert [s["student_id"] for s in p003_aaravs["data"]["students"]] == ["ST003"]


def test_s006_past_scheduled_session_is_bucketed_as_past(client: TestClient) -> None:
    upcoming = call_tool(
        client, "list_sessions", "ST002", "teen", {"student_id": "ST002", "status": "upcoming"}
    )
    upcoming_ids = [s["session_id"] for s in upcoming["data"]["sessions"]]
    assert "S006" not in upcoming_ids
    assert upcoming_ids == ["S020"]

    past = call_tool(
        client, "list_sessions", "ST002", "teen", {"student_id": "ST002", "status": "past"}
    )
    past_ids = [s["session_id"] for s in past["data"]["sessions"]]
    assert "S006" in past_ids


def test_s007_and_s008_utc_timestamps_normalized_to_ist(client: TestClient) -> None:
    # S007 is 2026-12-21T06:00:00Z == 2026-12-21T11:30:00+05:30 (> now 10:00 IST) -> upcoming
    st007_upcoming = call_tool(
        client, "list_sessions", "ST007", "teen", {"student_id": "ST007", "status": "upcoming"}
    )
    s007 = st007_upcoming["data"]["sessions"][0]
    assert s007["session_id"] == "S007"
    assert s007["start"] == "2026-12-21T11:30:00+05:30"

    # S008 is 2026-12-20T12:30:00Z == 2026-12-20T18:00:00+05:30 (< now) -> past
    st010_past = call_tool(
        client, "list_sessions", "ST010", "teen", {"student_id": "ST010", "status": "past"}
    )
    s008 = next(s for s in st010_past["data"]["sessions"] if s["session_id"] == "S008")
    assert s008["start"] == "2026-12-20T18:00:00+05:30"


def test_s009_cancelled_future_session_only_appears_when_status_omitted(
    client: TestClient,
) -> None:
    upcoming = call_tool(
        client, "list_sessions", "ST004", "teen", {"student_id": "ST004", "status": "upcoming"}
    )
    assert [s["session_id"] for s in upcoming["data"]["sessions"]] == ["S028"]

    past = call_tool(
        client, "list_sessions", "ST004", "teen", {"student_id": "ST004", "status": "past"}
    )
    assert "S009" not in [s["session_id"] for s in past["data"]["sessions"]]

    all_sessions = call_tool(client, "list_sessions", "ST004", "teen", {"student_id": "ST004"})
    all_ids = [s["session_id"] for s in all_sessions["data"]["sessions"]]
    assert "S009" in all_ids


def test_s057_duplicate_session_is_deduplicated(client: TestClient) -> None:
    res = call_tool(client, "list_sessions", "ST012", "teen", {"student_id": "ST012"})
    ids = [s["session_id"] for s in res["data"]["sessions"]]
    assert ids.count("S057") == 1


def test_st015_newly_joined_student_without_roadmap_or_progress(client: TestClient) -> None:
    roadmap = call_tool(client, "get_roadmap", "P015", "parent", {"student_id": "ST015"})
    assert roadmap["ok"] is False
    assert roadmap["error"]["code"] == "not_found"

    progress = call_tool(client, "get_progress", "P015", "parent", {"student_id": "ST015"})
    assert progress == {"ok": True, "data": {"entries": []}}

    sessions = call_tool(client, "list_sessions", "P015", "parent", {"student_id": "ST015"})
    assert [s["session_id"] for s in sessions["data"]["sessions"]] == ["S068"]


def test_progress_normalizes_mixed_dates_and_lowercase_student_id(client: TestClient) -> None:
    # L010 has "st003" in progress_logs.json
    st003 = call_tool(client, "get_progress", "ST003", "teen", {"student_id": "st003"})
    assert [e["log_id"] for e in st003["data"]["entries"]] == ["L010", "L009", "L011", "L012"]
    assert st003["data"]["entries"][0]["student_id"] == "ST003"

    # L006 has "17/12/2026" in progress_logs.json; must normalize and filter properly
    st002 = call_tool(
        client,
        "get_progress",
        "ST002",
        "teen",
        {"student_id": "ST002", "from": "2026-12-17", "to": "2026-12-17"},
    )
    assert st002["data"]["entries"] == [
        {
            "log_id": "L006",
            "student_id": "ST002",
            "date": "2026-12-17",
            "text": "Updated the project board and closed two tasks.",
        }
    ]


def test_progress_date_validation(client: TestClient) -> None:
    bad_fmt = call_tool(
        client,
        "get_progress",
        "P012",
        "parent",
        {"student_id": "ST012", "from": "17/12/2026"},
    )
    assert bad_fmt["ok"] is False
    assert bad_fmt["error"]["code"] == "invalid_request"

    inverted = call_tool(
        client,
        "get_progress",
        "P012",
        "parent",
        {"student_id": "ST012", "from": "2026-12-20", "to": "2026-12-01"},
    )
    assert inverted["ok"] is False
    assert inverted["error"]["code"] == "invalid_request"


def test_paused_student_status_preserved(client: TestClient) -> None:
    res = call_tool(client, "list_students", "P013", "parent", {})
    assert res["data"]["students"][0]["status"] == "paused"


def test_st002_roadmap_surfaces_l057_contradiction_warning(client: TestClient) -> None:
    st002 = call_tool(client, "get_roadmap", "P002", "parent", {"student_id": "ST002"})
    assert st002["ok"] is True
    assert "warnings" in st002["data"]
    assert any("L057" in w and "Build the first prototype" in w for w in st002["data"]["warnings"])

    st001 = call_tool(client, "get_roadmap", "ST001", "teen", {"student_id": "ST001"})
    assert "warnings" not in st001["data"]
