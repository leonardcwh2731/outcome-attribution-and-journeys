"""Strict evidence rules: what in a mailbox or calendar actually proves an outcome."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Iterable, List, Optional, Protocol

from outcome_attribution.models import CalendarEvent, Contact, Message

ALREADY_TALKING_DAYS = 45  # production value
GROUP_MEETING_OTHER_ORGS = 2  # production value
NOT_SENT_LABELS = frozenset({"DRAFT", "SCHEDULED"})
BOUNCE_SENDERS = ("mailer-daemon", "postmaster", "mail delivery subsystem")  # production value
AUTO_REPLY_SUBJECT_MARKERS = (  # production value
    "automatic reply", "auto-reply", "autoreply", "auto reply",
    "out of office", "out-of-office", "ooo", "vacation response",
)


def _org(address: str) -> str:
    """Organisation of an address, taken as its email domain."""
    return address.rsplit("@", 1)[-1].lower()


class Mailbox(Protocol):
    """Read-only view of one client's mail and calendar."""

    client_email: str

    def messages_involving(self, addresses: Iterable[str]) -> List[Message]:
        """Every message where any of `addresses` is in From, To or Cc."""

    def events_with(self, addresses: Iterable[str]) -> List[CalendarEvent]:
        """Every calendar event where any of `addresses` is an attendee."""


def is_sent(msg: Message) -> bool:
    """A draft or scheduled message was never delivered, so it proves nothing."""
    return not (set(msg.labels) & NOT_SENT_LABELS)


def is_auto_reply(msg: Message) -> bool:
    """Out-of-office and other automated replies (RFC 3834 header or subject marker)."""
    headers = {k.lower(): v.lower() for k, v in msg.headers.items()}
    auto = headers.get("auto-submitted", "").strip()
    if auto and auto != "no":
        return True
    if headers.get("x-autoreply", "") in ("yes", "true"):
        return True
    subject = msg.subject.lower()
    return any(marker in subject for marker in AUTO_REPLY_SUBJECT_MARKERS)


def is_bounce(msg: Message) -> bool:
    """A delivery-failure notice from a mail server."""
    return any(b in msg.sender.lower() for b in BOUNCE_SENDERS)


def client_sent_to_contact(msg: Message, client_email: str, contact: Contact) -> bool:
    """The client really sent this message with the contact on the To line.

    Cc and Bcc never count: being copied on someone else's thread is not outreach.
    """
    return (
        is_sent(msg)
        and msg.sender.lower() == client_email.lower()
        and any(contact.owns(addr) for addr in msg.to)
    )


def is_genuine_reply(msg: Message, contact: Contact) -> bool:
    """A real human message from the contact: not a bounce, not an auto-reply, not a draft."""
    return (
        is_sent(msg)
        and contact.owns(msg.sender)
        and not is_bounce(msg)
        and not is_auto_reply(msg)
    )


def bounce_for(msg: Message, contact: Contact) -> bool:
    """A bounce notice that names one of the contact's addresses."""
    body = msg.body.lower()
    return is_bounce(msg) and any(e.lower() in body for e in contact.emails)


def meeting_is_attributable(
    event: CalendarEvent, contact: Contact, client_email: str, contact_replied: bool = True
) -> bool:
    """A calendar event counts only if it is the contact, newly booked and live.

    A standing meeting created before the suggestion is not something we caused. And when the
    contact never replied, a call with guests from GROUP_MEETING_OTHER_ORGS or more other
    organisations means they were pulled into someone else's group call, not reconnected.
    A one-to-one booking with no email reply still counts.
    """
    if event.cancelled:
        return False
    if not any(contact.owns(a) for a in event.attendees):
        return False
    if event.created_at.date() < contact.suggested_on:
        return False
    if contact_replied:
        return True
    known = {_org(client_email)} | {_org(e) for e in contact.emails}
    other_orgs = {_org(a) for a in event.attendees} - known
    return len(other_orgs) < GROUP_MEETING_OTHER_ORGS


@dataclass
class Evidence:
    """Everything the strict rules accept for one contact, after the suggestion date."""

    sends: List[Message] = field(default_factory=list)
    replies: List[Message] = field(default_factory=list)
    meetings: List[CalendarEvent] = field(default_factory=list)
    bounced: bool = False
    already_talking_since: Optional[date] = None

    @property
    def already_talking(self) -> bool:
        """The contact was in a live conversation when we suggested them."""
        return self.already_talking_since is not None

    @property
    def first_reply_day(self) -> Optional[date]:
        """Day of the first genuine reply that came after our first send."""
        return self.replies[0].day if self.replies else None


def already_talking_since(messages: Iterable[Message], contact: Contact) -> Optional[date]:
    """Latest day the contact wrote in the window before the suggestion, if any.

    If they wrote within ALREADY_TALKING_DAYS before we suggested them, whatever follows is
    an existing conversation, not a reconnection the digest earned.
    """
    floor = contact.suggested_on - timedelta(days=ALREADY_TALKING_DAYS)
    days = [
        m.day for m in messages
        if is_genuine_reply(m, contact) and floor <= m.day < contact.suggested_on
    ]
    return max(days) if days else None


def gather_evidence(mailbox: Mailbox, contact: Contact) -> Evidence:
    """Apply every strict rule to one contact and return what survived."""
    client = mailbox.client_email
    messages = sorted(mailbox.messages_involving(contact.emails), key=lambda m: m.sent_at)
    after = [m for m in messages if m.day >= contact.suggested_on]

    sends = [m for m in after if client_sent_to_contact(m, client, contact)]
    first_send = sends[0].sent_at if sends else None
    replies = [
        m for m in after
        if first_send is not None and m.sent_at >= first_send and is_genuine_reply(m, contact)
    ]
    bounced = any(bounce_for(m, contact) for m in after)
    meetings = [
        e for e in mailbox.events_with(contact.emails)
        if meeting_is_attributable(e, contact, client, contact_replied=bool(replies))
    ]
    return Evidence(
        sends=sends,
        replies=replies,
        meetings=sorted(meetings, key=lambda e: e.start),
        bounced=bounced,
        already_talking_since=already_talking_since(messages, contact),
    )
