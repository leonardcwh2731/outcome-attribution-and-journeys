"""Real adapters are tested offline: request shapes and parsing only, never the network."""

from datetime import date, datetime

import pytest

from outcome_attribution.adapters import _http
from outcome_attribution.adapters.claude_sonnet import build_request
from outcome_attribution.adapters.google_workspace import gmail_query, list_url, parse_message
from outcome_attribution.adapters.supabase_momentum import event_row
from outcome_attribution.llm import MockLLM, default_llm


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("tests must not touch the network")
    monkeypatch.setattr(_http.urllib.request, "urlopen", refuse)


def test_gmail_query_covers_from_to_and_cc():
    q = gmail_query(["a@acme.example.com"])
    assert "from:a@acme.example.com" in q and "cc:a@acme.example.com" in q
    assert list_url(["a@acme.example.com"]).startswith("https://gmail.googleapis.com/")


def test_parse_gmail_metadata_payload():
    raw = {"id": "m1", "threadId": "t1", "labelIds": ["DRAFT"], "snippet": "hi",
           "payload": {"headers": [
               {"name": "From", "value": "Owner <owner@studio.example.com>"},
               {"name": "To", "value": "pat@acme.example.com"},
               {"name": "Cc", "value": "Lee <lee@globex.example.com>"},
               {"name": "Date", "value": "Mon, 02 Mar 2026 10:00:00 +0000"},
               {"name": "Auto-Submitted", "value": "auto-replied"}]}}
    msg = parse_message(raw)
    assert msg.sender == "owner@studio.example.com"
    assert msg.cc == ("lee@globex.example.com",) and msg.labels == ("DRAFT",)
    assert msg.sent_at == datetime(2026, 3, 2, 10) and msg.headers["Auto-Submitted"]


def test_supabase_row_and_claude_request_shapes():
    row = event_row("c@studio.example.com", "p1", "replied", date(2026, 3, 3),
                    datetime(2026, 3, 9, 18), "outcome_scan")
    assert row["event_day"] == "2026-03-03" and row["tile"] == "replied"
    body = build_request("hello", "claude-sonnet-4-6")
    assert body["messages"][0]["content"] == "hello"


def test_mock_is_the_default_even_with_a_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "placeholder")
    monkeypatch.delenv("OUTCOME_ATTRIBUTION_LIVE", raising=False)
    assert isinstance(default_llm(), MockLLM)
