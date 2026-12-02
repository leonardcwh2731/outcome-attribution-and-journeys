"""Credit each reply to the outreach step that earned it (initial, follow-up 1 or 2)."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Sequence, Tuple

from outcome_attribution.models import Message

INITIAL = "initial"
FOLLOW_UP_1 = "follow_up_1"
FOLLOW_UP_2 = "follow_up_2"
STAGES = (INITIAL, FOLLOW_UP_1, FOLLOW_UP_2)
STAGE_LABELS = {INITIAL: "Initial", FOLLOW_UP_1: "Follow-up 1", FOLLOW_UP_2: "Follow-up 2"}


def send_ledger(sends: Sequence[Message]) -> List[Tuple[str, datetime]]:
    """Label the client's sends in order. Sends beyond the third stay in the last stage."""
    ordered = sorted(sends, key=lambda m: m.sent_at)
    return [(STAGES[min(i, len(STAGES) - 1)], m.sent_at) for i, m in enumerate(ordered)]


def stage_for_time(
    ledger: Sequence[Tuple[str, datetime]], event_at: datetime
) -> Optional[str]:
    """The latest send on or before `event_at`. None if the event predates every send."""
    best: Optional[Tuple[str, datetime]] = None
    for stage, sent_at in ledger:
        if sent_at <= event_at and (best is None or sent_at >= best[1]):
            best = (stage, sent_at)
    return best[0] if best else None


def credit_first_reply(sends: Sequence[Message], replies: Sequence[Message]) -> Optional[str]:
    """Which outreach step broke the silence.

    Only the FIRST reply is credited, so each contact counts in exactly one stage and the
    three stage counts add up to the number of people who replied.
    """
    if not replies:
        return None
    first = min(replies, key=lambda m: m.sent_at)
    return stage_for_time(send_ledger(sends), first.sent_at)
