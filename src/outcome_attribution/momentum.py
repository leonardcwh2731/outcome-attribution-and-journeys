"""Momentum: an append-only event log, tile totals, and arrows since the last report."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional

TILES = ("reached_out", "replied", "meeting")
TILE_LABELS = {"reached_out": "Reached out", "replied": "Replied", "meeting": "Meetings"}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS momentum_event (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_pk TEXT NOT NULL,
    tile TEXT NOT NULL,
    event_day TEXT NOT NULL,
    detected_at TEXT NOT NULL,
    source TEXT NOT NULL,
    UNIQUE (contact_pk, tile, event_day)
);
CREATE TABLE IF NOT EXISTS momentum_report (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_at TEXT NOT NULL,
    totals TEXT NOT NULL,
    arrows TEXT NOT NULL
);
"""


@dataclass
class Report:
    """What one client report showed: totals per tile and the change since the last one."""

    report_at: datetime
    totals: Dict[str, int]
    arrows: Dict[str, int]
    names: Dict[str, List[str]] = field(default_factory=dict)

    def lines(self) -> List[str]:
        """Readable tile lines such as 'Replied      4  (+2)'."""
        out = []
        for tile in TILES:
            arrow = self.arrows.get(tile, 0)
            mark = f"(+{arrow})" if arrow else "(no change)"
            out.append(f"{TILE_LABELS[tile]:<12}{self.totals.get(tile, 0):>3}  {mark}")
        return out


class MomentumLog:
    """Append-only log of momentum events, stored in SQLite.

    Events are recorded when they are detected and never updated. A reply or meeting is only
    accepted for a contact that already has a reached-out event, so a reply in a thread we
    never started cannot inflate the numbers.
    """

    def __init__(self, path: str = ":memory:") -> None:
        self.db = sqlite3.connect(path)
        self.db.executescript(_SCHEMA)

    def has_event(self, contact_pk: str, tile: str) -> bool:
        """True if the contact already has any event on `tile`."""
        row = self.db.execute(
            "SELECT 1 FROM momentum_event WHERE contact_pk=? AND tile=? LIMIT 1",
            (contact_pk, tile),
        ).fetchone()
        return row is not None

    def record(self, contact_pk: str, tile: str, event_day: date,
               detected_at: datetime, source: str = "outcome_scan") -> bool:
        """Append one event. Returns False if it was a duplicate or failed the gate."""
        if tile not in TILES:
            raise ValueError(f"unknown tile {tile!r}")
        if tile != "reached_out" and not self.has_event(contact_pk, "reached_out"):
            return False
        cur = self.db.execute(
            "INSERT OR IGNORE INTO momentum_event "
            "(contact_pk, tile, event_day, detected_at, source) VALUES (?,?,?,?,?)",
            (contact_pk, tile, event_day.isoformat(), detected_at.isoformat(), source),
        )
        self.db.commit()
        return cur.rowcount == 1

    def totals(self, as_of: datetime) -> Dict[str, int]:
        """Distinct contacts per tile among events known (detected) by `as_of`."""
        rows = self.db.execute(
            "SELECT tile, COUNT(DISTINCT contact_pk) FROM momentum_event "
            "WHERE detected_at <= ? GROUP BY tile",
            (as_of.isoformat(),),
        ).fetchall()
        out = {t: 0 for t in TILES}
        out.update(dict(rows))
        return out

    def new_contacts(self, after: Optional[datetime], until: datetime) -> Dict[str, List[str]]:
        """Contacts whose FIRST event on a tile was detected in (after, until]."""
        rows = self.db.execute(
            "SELECT tile, contact_pk, MIN(detected_at) FROM momentum_event "
            "GROUP BY tile, contact_pk"
        ).fetchall()
        lo = after.isoformat() if after else ""
        out: Dict[str, List[str]] = {t: [] for t in TILES}
        for tile, pk, first in rows:
            if lo < first <= until.isoformat():
                out[tile].append(pk)
        return {t: sorted(v) for t, v in out.items()}

    def report(self, report_at: datetime) -> Report:
        """Build and store the report a client would see at `report_at`."""
        prev = self.last_report()
        names = self.new_contacts(prev.report_at if prev else None, report_at)
        rep = Report(
            report_at=report_at,
            totals=self.totals(report_at),
            arrows={t: len(v) for t, v in names.items()},
            names=names,
        )
        self.db.execute(
            "INSERT INTO momentum_report (report_at, totals, arrows) VALUES (?,?,?)",
            (report_at.isoformat(), json.dumps(rep.totals), json.dumps(rep.arrows)),
        )
        self.db.commit()
        return rep

    def reports(self) -> List[Report]:
        """Every stored report, oldest first."""
        rows = self.db.execute(
            "SELECT report_at, totals, arrows FROM momentum_report ORDER BY id"
        ).fetchall()
        return [Report(datetime.fromisoformat(a), json.loads(t), json.loads(r))
                for a, t, r in rows]

    def last_report(self) -> Optional[Report]:
        """The most recent stored report, if any."""
        reps = self.reports()
        return reps[-1] if reps else None
