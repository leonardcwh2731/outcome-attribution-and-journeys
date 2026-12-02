"""Momentum audit: re-check the numbers before a client reads them. Reports, never rewrites."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from outcome_attribution.momentum import TILES, MomentumLog


@dataclass(frozen=True)
class Finding:
    """One problem the audit found."""

    severity: str  # "error" or "warning"
    code: str
    message: str


def audit(log: MomentumLog) -> List[Finding]:
    """Check every stored report and the event log. Returns findings; changes nothing.

    Checks:
      conservation       previous total + arrow == new total, for every consecutive pair
      history_changed    a past report's totals no longer match what the log says today
      tile_decreased     a total went down between two reports
      orphan_outcome     a reply or meeting with no reached-out event for that contact
      future_event       an event dated after it was detected
    """
    findings: List[Finding] = []
    reports = log.reports()

    for prev, cur in zip(reports, reports[1:]):
        for tile in TILES:
            p, a, c = prev.totals.get(tile, 0), cur.arrows.get(tile, 0), cur.totals.get(tile, 0)
            if p + a != c:
                findings.append(Finding("error", "conservation",
                    f"{tile}: {p} + {a} != {c} at {cur.report_at:%Y-%m-%d}"))
            if c < p:
                findings.append(Finding("error", "tile_decreased",
                    f"{tile}: {p} -> {c} at {cur.report_at:%Y-%m-%d}"))

    for rep in reports:
        now_says = log.totals(rep.report_at)
        for tile in TILES:
            if now_says.get(tile, 0) != rep.totals.get(tile, 0):
                findings.append(Finding("error", "history_changed",
                    f"{tile} at {rep.report_at:%Y-%m-%d}: client saw "
                    f"{rep.totals.get(tile, 0)}, log now says {now_says.get(tile, 0)}"))

    orphans = log.db.execute(
        "SELECT DISTINCT e.contact_pk, e.tile FROM momentum_event e "
        "WHERE e.tile != 'reached_out' AND NOT EXISTS (SELECT 1 FROM momentum_event r "
        "WHERE r.contact_pk = e.contact_pk AND r.tile = 'reached_out')"
    ).fetchall()
    for pk, tile in orphans:
        findings.append(Finding("error", "orphan_outcome",
                                f"{pk} has a {tile} event but no reached-out event"))

    future = log.db.execute(
        "SELECT contact_pk, tile, event_day FROM momentum_event "
        "WHERE event_day > substr(detected_at, 1, 10)"
    ).fetchall()
    for pk, tile, day in future:
        findings.append(Finding("warning", "future_event",
                                f"{pk} {tile} dated {day}, after it was detected"))
    return findings
