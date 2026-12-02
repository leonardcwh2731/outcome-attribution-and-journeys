"""Supabase (Postgres via PostgREST) store for the append-only momentum log.

Production keeps the log in a Postgres table with a unique index on
(client, contact, event type, event day). Inserts use `on_conflict` + `ignore-duplicates`, so a
re-run never writes a second row and this adapter never updates or deletes. (Production's
nightly scan separately removes rows the outcome evidence no longer supports.)
Env: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY.
"""

from __future__ import annotations

import os
import urllib.parse
from datetime import date, datetime
from typing import Dict, List

from outcome_attribution.adapters._http import request_json

TABLE = "momentum_event"
CONFLICT = "client_email,contact_pk,tile,event_day"


def event_row(client_email: str, contact_pk: str, tile: str, event_day: date,
              detected_at: datetime, source: str) -> Dict[str, str]:
    """One row as stored in Postgres."""
    return {"client_email": client_email, "contact_pk": contact_pk, "tile": tile,
            "event_day": event_day.isoformat(), "detected_at": detected_at.isoformat(),
            "source": source}


class SupabaseMomentumStore:
    """Append and read momentum events for one client."""

    def __init__(self, client_email: str) -> None:
        self.client_email = client_email
        self._base = os.environ["SUPABASE_URL"].rstrip("/") + "/rest/v1"
        key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        self._headers = {"apikey": key, "Authorization": f"Bearer {key}"}

    def append(self, contact_pk: str, tile: str, event_day: date, detected_at: datetime,
               source: str = "outcome_scan") -> None:
        """Insert one event; a duplicate is silently ignored by the unique index."""
        url = f"{self._base}/{TABLE}?on_conflict={CONFLICT}"
        headers = {**self._headers, "Prefer": "resolution=ignore-duplicates"}
        row = event_row(self.client_email, contact_pk, tile, event_day, detected_at, source)
        request_json("POST", url, headers, [row])

    def events(self) -> List[Dict[str, str]]:
        """Every stored event for this client, oldest detection first."""
        params = urllib.parse.urlencode({"client_email": f"eq.{self.client_email}",
                                         "order": "detected_at.asc", "select": "*"})
        return request_json("GET", f"{self._base}/{TABLE}?{params}", self._headers) or []
