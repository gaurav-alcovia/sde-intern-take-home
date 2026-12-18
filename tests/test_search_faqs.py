from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from .conftest import call_tool


def test_newer_policy_supersedes_stale_duplicates_completely(
    client: TestClient,
) -> None:
    resched = call_tool(
        client,
        "search_faqs",
        "P001",
        "parent",
        {"query": "how do I reschedule a session"},
    )
    assert resched["ok"] is True
    resched_ids = [r["faq_id"] for r in resched["data"]["results"]]
    assert resched_ids[0] == "F017"
    assert "F002" not in resched_ids

    refund = call_tool(
        client,
        "search_faqs",
        "P001",
        "parent",
        {"query": "what is the refund policy"},
    )
    assert refund["ok"] is True
    refund_ids = [r["faq_id"] for r in refund["data"]["results"]]
    assert refund_ids[0] == "F018"
    assert "F003" not in refund_ids


def test_stemming_matches_inflected_terms(client: TestClient) -> None:
    res = call_tool(client, "search_faqs", "ST001", "teen", {"query": "rescheduling workshops"})
    assert res["ok"] is True
    ids = [r["faq_id"] for r in res["data"]["results"]]
    assert "F017" in ids or "F009" in ids


def test_internal_faqs_are_hidden_from_teens_and_parents_but_visible_to_coaches(
    client: TestClient,
) -> None:
    for caller_id, role in [("ST001", "teen"), ("P001", "parent")]:
        sla = call_tool(client, "search_faqs", caller_id, role, {"query": "escalation SLA"})
        assert sla["ok"] is True
        assert all(r["faq_id"] not in {"F020", "F021"} for r in sla["data"]["results"])

        retention = call_tool(
            client,
            "search_faqs",
            caller_id,
            role,
            {"query": "what retention discount can a coach offer"},
        )
        assert retention["ok"] is True
        assert all(r["faq_id"] not in {"F020", "F021"} for r in retention["data"]["results"])

    coach_sla = call_tool(client, "search_faqs", "C01", "coach", {"query": "escalation SLA"})
    assert coach_sla["data"]["results"][0]["faq_id"] == "F021"

    coach_retention = call_tool(
        client, "search_faqs", "C01", "coach", {"query": "retention discount coach"}
    )
    assert coach_retention["data"]["results"][0]["faq_id"] == "F020"


@pytest.mark.parametrize("query", ["", "   ", "???", "how do i", "what is the"])
def test_empty_or_stopword_only_query_needs_clarification(client: TestClient, query: str) -> None:
    body = call_tool(client, "search_faqs", "ST001", "teen", {"query": query})
    assert body["ok"] is False
    assert body["error"]["code"] == "needs_clarification"


def test_unmatched_query_returns_empty_results_instead_of_guessing(client: TestClient) -> None:
    body = call_tool(
        client,
        "search_faqs",
        "P001",
        "parent",
        {"query": "quantum physics bus route"},
    )
    assert body == {"ok": True, "data": {"results": []}}


def test_faq_results_capped_at_five_and_exclude_internal_metadata(client: TestClient) -> None:
    body = call_tool(client, "search_faqs", "C01", "coach", {"query": "session coach mentor"})
    results = body["data"]["results"]
    assert 1 <= len(results) <= 5
    for item in results:
        assert set(item.keys()) == {"faq_id", "question", "answer", "updated_at"}
