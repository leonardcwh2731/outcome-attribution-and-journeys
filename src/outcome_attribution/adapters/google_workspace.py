"""Gmail API + Google Calendar API mailbox, read-only scopes.

Implements the `evidence.Mailbox` protocol against the real endpoints. The OAuth access token
comes from the GOOGLE_OAUTH_ACCESS_TOKEN env var (granted with gmail.readonly and
calendar.readonly). Message bodies are never stored; only headers and a snippet are read.
"""

from __future__ import annotations

import os
import urllib.parse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, Iterable, List

from outcome_attribution.adapters._http import request_json
from outcome_attribution.models import CalendarEvent, Message

GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
CALENDAR = "https://www.googleapis.com/calendar/v3/calendars/primary"
HEADERS = ("From", "To", "Cc", "Subject", "Date", "Auto-Submitted", "X-Autoreply")


def gmail_query(addresses: Iterable[str]) -> str:
    """Search covering every address in From, To or Cc (drafts are filtered later by label)."""
    parts = [f"from:{a} OR to:{a} OR cc:{a}" for a in addresses]
    return " OR ".join(f"({p})" for p in parts)


def list_url(addresses: Iterable[str], page_token: str = "") -> str:
    """The users.messages.list URL for a set of addresses."""
    params = {"q": gmail_query(addresses), "maxResults": "100", "includeSpamTrash": "false"}
    if page_token:
        params["pageToken"] = page_token
    return f"{GMAIL}/messages?{urllib.parse.urlencode(params)}"


def _split(value: str) -> tuple:
    return tuple(a.strip().split("<")[-1].rstrip(">").lower()
                 for a in value.split(",") if "@" in a)


def parse_message(raw: Dict) -> Message:
    """Turn a users.messages.get (format=metadata) payload into a Message."""
    h = {x["name"]: x["value"] for x in raw.get("payload", {}).get("headers", [])}
    try:
        sent = parsedate_to_datetime(h.get("Date", ""))
    except (TypeError, ValueError):
        sent = datetime.fromtimestamp(int(raw["internalDate"]) / 1000, tz=timezone.utc)
    sent = sent.astimezone(timezone.utc).replace(tzinfo=None)
    return Message(
        id=raw["id"], thread_id=raw.get("threadId", ""),
        sender=(_split(h.get("From", "")) or ("",))[0], to=_split(h.get("To", "")),
        cc=_split(h.get("Cc", "")), subject=h.get("Subject", ""),
        body=raw.get("snippet", ""), sent_at=sent, labels=tuple(raw.get("labelIds", [])),
        headers={k: v for k, v in h.items() if k in ("Auto-Submitted", "X-Autoreply")},
    )


class GoogleWorkspaceMailbox:
    """Read-only Gmail + Calendar access for one client."""

    def __init__(self, client_email: str, token: str = "") -> None:
        self.client_email = client_email
        self._auth = {"Authorization": f"Bearer {token or os.environ['GOOGLE_OAUTH_ACCESS_TOKEN']}"}

    def messages_involving(self, addresses: Iterable[str]) -> List[Message]:
        """Every message touching the addresses, with metadata headers only."""
        addresses = list(addresses)
        out, token = [], ""
        while True:
            page = request_json("GET", list_url(addresses, token), self._auth) or {}
            for ref in page.get("messages", []):
                fields = "&".join(f"metadataHeaders={x}" for x in HEADERS)
                url = f"{GMAIL}/messages/{ref['id']}?format=metadata&{fields}"
                out.append(parse_message(request_json("GET", url, self._auth)))
            token = page.get("nextPageToken", "")
            if not token:
                return out

    def events_with(self, addresses: Iterable[str]) -> List[CalendarEvent]:
        """Calendar events where any address is an attendee (cancelled ones included)."""
        wanted = {a.lower() for a in addresses}
        out = []
        for address in wanted:
            params = urllib.parse.urlencode({"q": address, "showDeleted": "true",
                                             "singleEvents": "true", "maxResults": "250"})
            page = request_json("GET", f"{CALENDAR}/events?{params}", self._auth) or {}
            for e in page.get("items", []):
                attendees = tuple(a.get("email", "").lower() for a in e.get("attendees", []))
                if not wanted & set(attendees):
                    continue
                start = e.get("start", {}).get("dateTime") or e.get("start", {}).get("date")
                out.append(CalendarEvent(
                    id=e["id"], title=e.get("summary", ""), attendees=attendees,
                    created_at=_iso(e["created"]), start=_iso(start),
                    online=bool(e.get("hangoutLink") or e.get("conferenceData")),
                    cancelled=e.get("status") == "cancelled",
                ))
        return list({e.id: e for e in out}.values())


def _iso(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
