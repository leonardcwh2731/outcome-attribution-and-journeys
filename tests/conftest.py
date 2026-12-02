"""Small builders so each test states only what it is about."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List

import pytest

from outcome_attribution.mailbox import FixtureMailbox
from outcome_attribution.models import CalendarEvent, Contact, Message

CLIENT = "owner@studio.example.com"
SUGGESTED = date(2026, 3, 2)


def at(day: int, hour: int = 10) -> datetime:
    """Datetime `day` days after the suggestion."""
    return datetime.combine(SUGGESTED, datetime.min.time()) + timedelta(days=day, hours=hour)


@pytest.fixture
def contact() -> Contact:
    emails = ("pat@northwind.example.com", "pat@oldco.example.com")
    return Contact("c-1", "Pat Example", emails, SUGGESTED)


def send(day: int, to: str = "pat@northwind.example.com", **kw) -> Message:
    return Message(f"s{day}-{kw.get('hour', 10)}", "t", CLIENT, (to,), tuple(kw.get("cc", ())),
                   "Hello", kw.get("body", "hello"), at(day, kw.get("hour", 10)),
                   tuple(kw.get("labels", ())))


def reply(day: int, sender: str = "pat@northwind.example.com", **kw) -> Message:
    return Message(f"r{day}-{kw.get('hour', 12)}", "t", sender, (CLIENT,), (),
                   kw.get("subject", "Re: Hello"), kw.get("body", "great to hear"),
                   at(day, kw.get("hour", 12)), tuple(kw.get("labels", ())),
                   dict(kw.get("headers", {})))


def event(created_day: int, start_day: int, attendees=("pat@northwind.example.com",),
          **kw) -> CalendarEvent:
    return CalendarEvent(f"e{created_day}", "Catch up", (CLIENT, *attendees),
                         at(created_day), at(start_day), kw.get("online", True),
                         kw.get("cancelled", False))


def mailbox(messages: List[Message], events: List[CalendarEvent] = ()) -> FixtureMailbox:
    return FixtureMailbox(CLIENT, list(messages), list(events))
