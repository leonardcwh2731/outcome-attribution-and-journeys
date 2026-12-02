"""Plain data records shared across the package."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, Tuple


@dataclass(frozen=True)
class Message:
    """One email in the client's mailbox, reduced to the fields attribution needs."""

    id: str
    thread_id: str
    sender: str
    to: Tuple[str, ...]
    cc: Tuple[str, ...]
    subject: str
    body: str
    sent_at: datetime
    labels: Tuple[str, ...] = ()
    headers: Dict[str, str] = field(default_factory=dict, hash=False, compare=False)

    @property
    def day(self) -> date:
        """Calendar day the message was sent."""
        return self.sent_at.date()


@dataclass(frozen=True)
class CalendarEvent:
    """One event on the client's calendar."""

    id: str
    title: str
    attendees: Tuple[str, ...]
    created_at: datetime
    start: datetime
    online: bool = True
    cancelled: bool = False


@dataclass(frozen=True)
class Contact:
    """A contact the system suggested to the client on `suggested_on`."""

    pk: str
    name: str
    emails: Tuple[str, ...]
    suggested_on: date

    def owns(self, address: str) -> bool:
        """True if `address` is one of this contact's addresses (case-insensitive)."""
        return address.strip().lower() in {e.lower() for e in self.emails}
