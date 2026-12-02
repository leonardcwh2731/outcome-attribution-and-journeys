"""A fixture-backed mailbox so the whole pipeline runs with no Google account."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, List, Optional

from outcome_attribution.models import CalendarEvent, Contact, Message


class FixtureMailbox:
    """Reads messages and events from JSON. `as_of` hides anything that has not happened yet.

    A real adapter would implement the same two methods against the Gmail and Calendar APIs
    with read-only scopes.
    """

    def __init__(self, client_email: str, messages: List[Message],
                 events: List[CalendarEvent], as_of: Optional[datetime] = None) -> None:
        self.client_email = client_email
        self._messages = messages
        self._events = events
        self.as_of = as_of

    def at(self, as_of: datetime) -> FixtureMailbox:
        """The same mailbox as it looked at `as_of`."""
        return FixtureMailbox(self.client_email, self._messages, self._events, as_of)

    def _visible(self, when: datetime) -> bool:
        return self.as_of is None or when <= self.as_of

    def messages_involving(self, addresses: Iterable[str]) -> List[Message]:
        """Messages where any address is in From, To or Cc, plus bounces that name it."""
        wanted = {a.lower() for a in addresses}
        out = []
        for m in self._messages:
            if not self._visible(m.sent_at):
                continue
            in_headers = wanted & {a.lower() for a in (m.sender, *m.to, *m.cc)}
            names_it = any(a in m.body.lower() for a in wanted)
            if in_headers or (names_it and "mailer-daemon" in m.sender.lower()):
                out.append(m)
        return out

    def events_with(self, addresses: Iterable[str]) -> List[CalendarEvent]:
        """Events with any address among the attendees, created by `as_of`."""
        wanted = {a.lower() for a in addresses}
        return [
            e for e in self._events
            if self._visible(e.created_at) and wanted & {a.lower() for a in e.attendees}
        ]

    @classmethod
    def load(cls, folder: Path) -> FixtureMailbox:
        """Load `mailbox.json` from a fixture folder."""
        raw = json.loads((folder / "mailbox.json").read_text())
        messages = [
            Message(
                id=m["id"], thread_id=m["thread_id"], sender=m["from"],
                to=tuple(m.get("to", [])), cc=tuple(m.get("cc", [])),
                subject=m.get("subject", ""), body=m.get("body", ""),
                sent_at=datetime.fromisoformat(m["sent_at"]),
                labels=tuple(m.get("labels", [])), headers=dict(m.get("headers", {})),
            )
            for m in raw["messages"]
        ]
        events = [
            CalendarEvent(
                id=e["id"], title=e["title"], attendees=tuple(e["attendees"]),
                created_at=datetime.fromisoformat(e["created_at"]),
                start=datetime.fromisoformat(e["start"]),
                online=e.get("online", True), cancelled=e.get("cancelled", False),
            )
            for e in raw["events"]
        ]
        return cls(raw["client_email"], messages, events)


def load_contacts(folder: Path) -> List[Contact]:
    """Load `contacts.json` from a fixture folder."""
    raw = json.loads((folder / "contacts.json").read_text())
    return [
        Contact(pk=c["pk"], name=c["name"], emails=tuple(c["emails"]),
                suggested_on=date.fromisoformat(c["suggested_on"]))
        for c in raw
    ]
