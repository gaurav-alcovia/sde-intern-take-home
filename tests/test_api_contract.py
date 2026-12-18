from __future__ import annotations

from pathlib import Path

import pytest
from alcovia_tools.config import Settings
from fastapi.testclient import TestClient

from .conftest import DATA_DIR, call_tool, load_sample_calls


def test_health_endpoint_reports_meta_now(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "ok": True,
        "data": {"status": "healthy", "now": "2026-12-21T10:00:00+05:30"},
    }


def test_get_tools_returns_all_eight_valid_schemas(client: TestClient) -> None:
    response = client.get("/tools")
    assert response.status_code == 200
    tools = response.json()["tools"]
    names = [t["name"] for t in tools]
    assert names == [
        "list_students",
        "get_roadmap",
        "list_sessions",
        "get_progress",
        "search_faqs",
        "reschedule_session",
        "escalate_to_coach",
        "log_feedback",
    ]
    for tool in tools:
        assert isinstance(tool["description"], str) and len(tool["description"]) > 40
        params = tool["parameters"]
        assert params["type"] == "object"
        assert params["additionalProperties"] is False
        assert isinstance(params["properties"], dict)


@pytest.mark.parametrize("sample", load_sample_calls(), ids=lambda s: s["tool"])
def test_sample_calls_match_expected_contract(client: TestClient, sample: dict) -> None:
    req = sample["request"]
    actual = call_tool(
        client,
        sample["tool"],
        req["caller_id"],
        req["role"],
        req["args"],
    )
    expected = sample["response"]
    assert actual["ok"] is True

    if sample["tool"] == "search_faqs":
        # Sample note: right entry comes first; extra relevant entries after it are allowed.
        expected_first = expected["data"]["results"][0]
        assert actual["data"]["results"][0] == expected_first
    else:
        assert actual == expected


def test_unknown_tool_returns_not_found(client: TestClient) -> None:
    body = call_tool(client, "delete_student", "C01", "coach", {"student_id": "ST001"})
    assert body["ok"] is False
    assert body["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    "raw_body,content_type",
    [
        ("{not valid json", "application/json"),
        ("[]", "application/json"),
        ('"hello"', "application/json"),
        ('{"caller_id": "", "role": "parent", "args": {}}', "application/json"),
        ('{"caller_id": "P001", "role": "", "args": {}}', "application/json"),
        ('{"caller_id": "P001", "role": "parent", "args": []}', "application/json"),
        ('{"caller_id": "P001", "role": "parent", "args": null}', "application/json"),
    ],
)
def test_malformed_request_envelopes_return_invalid_request(
    client: TestClient, raw_body: str, content_type: str
) -> None:
    response = client.post(
        "/tools/list_students",
        content=raw_body,
        headers={"Content-Type": content_type},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"


def test_unexpected_tool_argument_is_rejected(client: TestClient) -> None:
    body = call_tool(
        client,
        "get_progress",
        "P012",
        "parent",
        {"student_id": "ST012", "from_date": "2026-11-01"},
    )
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"
    assert "from_date" in body["error"]["message"]


def test_non_string_argument_is_rejected(client: TestClient) -> None:
    body = call_tool(
        client,
        "list_students",
        "P001",
        "parent",
        {"name": ["Ishaan"]},
    )
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"


def test_reset_restores_dataset_and_clears_action_log(
    client: TestClient, actions_log_path: Path
) -> None:
    res = call_tool(
        client,
        "reschedule_session",
        "P014",
        "parent",
        {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"},
    )
    assert res["ok"] is True
    assert actions_log_path.read_text(encoding="utf-8").strip() != ""

    reset_resp = client.post("/reset")
    assert reset_resp.status_code == 200
    assert reset_resp.json() == {"ok": True, "data": {"reset": True}}
    assert actions_log_path.read_text(encoding="utf-8") == ""

    sessions = call_tool(
        client, "list_sessions", "P014", "parent", {"student_id": "ST014", "status": "upcoming"}
    )
    s005 = next(s for s in sessions["data"]["sessions"] if s["session_id"] == "S005")
    assert s005["start"] == "2026-12-29T16:30:00+05:30"


def test_settings_validation_rejects_bad_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DATA_DIR", str(DATA_DIR))
    monkeypatch.setenv("APP_PORT", "99999")
    with pytest.raises(ValueError, match="APP_PORT"):
        Settings.from_env(tmp_path)

    monkeypatch.setenv("APP_PORT", "8000")
    monkeypatch.setenv("LOG_LEVEL", "VERBOSE")
    with pytest.raises(ValueError, match="LOG_LEVEL"):
        Settings.from_env(tmp_path)

    monkeypatch.setenv("LOG_LEVEL", "INFO")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "missing_dir"))
    with pytest.raises(ValueError, match="DATA_DIR"):
        Settings.from_env(tmp_path)
