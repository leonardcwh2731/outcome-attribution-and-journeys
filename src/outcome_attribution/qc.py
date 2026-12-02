"""Outcome QC: re-verify stored outcomes against strict evidence and only ever lower them."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from outcome_attribution.evidence import Evidence, Mailbox, gather_evidence
from outcome_attribution.models import Contact
from outcome_attribution.stages import Stage


@dataclass(frozen=True)
class Correction:
    """One stored outcome QC lowered."""

    contact_pk: str
    was: Stage
    now: Stage
    reason: str


def strict_ceiling(ev: Evidence) -> Stage:
    """The highest evidence-ladder stage the strict rules can prove."""
    if ev.already_talking or not ev.sends:
        return Stage.SUGGESTED
    if ev.meetings:
        return Stage.MEETING
    if ev.replies:
        return Stage.REPLIED
    return Stage.REACHED_OUT


def _reason(ev: Evidence) -> str:
    if ev.already_talking:
        return "already in a live conversation when suggested"
    if not ev.sends:
        return "no message sent by the client with the contact on To"
    if not ev.replies:
        return "no genuine reply (auto-replies and bounces excluded)"
    return "no attributable meeting on the calendar"


def run_qc(mailbox: Mailbox, contacts: List[Contact],
           stored: Dict[str, Stage]) -> List[Correction]:
    """Lower any stored stage the strict evidence cannot support. Never raises a stage.

    Stages above MEETING come from the journey, not the mailbox, so they are left alone as
    long as the contact genuinely replied. Upgrades belong to the scan, not to QC.
    """
    corrections: List[Correction] = []
    for c in contacts:
        current = stored.get(c.pk, Stage.SUGGESTED)
        ev = gather_evidence(mailbox, c)
        ceiling = strict_ceiling(ev)
        if current > Stage.MEETING and ceiling >= Stage.REPLIED:
            continue
        if ceiling < current:
            corrections.append(Correction(c.pk, current, ceiling, _reason(ev)))
            stored[c.pk] = ceiling
    return corrections
