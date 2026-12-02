"""The phase taxonomy. One place defines every phase, its actor and its meaning."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass(frozen=True)
class Phase:
    """One kind of step a reconnection can take."""

    key: str
    label: str
    actor: str  # "client", "contact", "mutual" or "system"
    group: str = ""  # "meeting", "proposal", "referral", "closed" or ""
    once: bool = False  # happens at most once, so repeats fold into one box
    trailing: bool = False  # a time-state shown at the end, never classified


def _p(key: str, label: str, actor: str, **kw: object) -> Phase:
    return Phase(key, label, actor, **kw)  # type: ignore[arg-type]


PHASES: Dict[str, Phase] = {
    p.key: p for p in (
        _p("reply", "Replied to outreach", "contact", once=True),
        _p("scheduling", "Scheduling a meeting", "mutual", group="meeting"),
        _p("meeting_held", "Meeting held", "mutual", group="meeting", once=True),
        _p("online_meeting", "Online meeting", "mutual", group="meeting", once=True),
        _p("offline_meeting", "In-person meeting", "mutual", group="meeting", once=True),
        _p("shared_estimate", "Shared a rough estimate", "client", group="proposal"),
        _p("sent_proposal", "Sent a proposal", "client", group="proposal", once=True),
        _p("sent_revised_proposal", "Sent a revised proposal", "client", group="proposal"),
        _p("asks_for_discount", "Asked for a discount", "contact", group="proposal"),
        _p("refer_external", "Referred someone", "contact", group="referral"),
        _p("not_right_time", "Not the right time", "contact"),
        _p("deal_won", "Closed won", "contact", group="closed", once=True),
        _p("deal_lost", "Closed lost", "contact", group="closed", once=True),
        _p("conversation_ended", "Conversation ended", "mutual", once=True),
        _p("pend_contact_reply", "Pending contact reply", "system", trailing=True),
        _p("pend_client_reply", "Pending client reply", "system", trailing=True),
        _p("follow_up_later", "Follow up later", "system", trailing=True),
    )
}

MEETING_KEYS = frozenset({"meeting_held", "online_meeting", "offline_meeting"})
TRAILING_KEYS = frozenset(k for k, p in PHASES.items() if p.trailing)
CLASSIFIABLE_KEYS = frozenset(k for k, p in PHASES.items() if not p.trailing)


def phase(key: str) -> Optional[Phase]:
    """Look up a phase by key; None for unknown keys."""
    return PHASES.get(key)


@dataclass
class Box:
    """One phase on a contact's journey chart."""

    key: str
    at: str  # ISO day the phase started
    at_end: str = ""
    summary: str = ""
    edited: bool = False  # set when the operator changed this box by hand
    extra: Dict[str, str] = field(default_factory=dict)

    @property
    def label(self) -> str:
        """Display label from the taxonomy."""
        p = PHASES.get(self.key)
        return p.label if p else self.key

    @property
    def actor(self) -> str:
        """Canonical actor from the taxonomy, never a per-message guess."""
        p = PHASES.get(self.key)
        return p.actor if p else "system"

    @property
    def identity(self) -> tuple:
        """What makes two boxes the same event: phase and start day."""
        return (self.key, self.at)

    def to_dict(self) -> Dict[str, object]:
        """JSON-friendly form."""
        return {
            "key": self.key, "label": self.label, "actor": self.actor, "at": self.at,
            "at_end": self.at_end, "summary": self.summary, "edited": self.edited,
        }


def deal_flags(boxes: list[Box]) -> Dict[str, bool]:
    """Which deal milestones the journey proves for THIS contact: proposal, closed (won).

    A referral is deliberately absent: it is credited to the person who was referred, not to
    the contact who made the introduction. See `referees`.
    """
    keys = {b.key for b in boxes}
    return {
        "proposal": bool(keys & {"sent_proposal", "sent_revised_proposal", "deal_won"}),
        "closed": "deal_won" in keys,
    }


def referees(boxes: list[Box]) -> list[tuple[str, str]]:
    """(referee email, day) for every referral box that names the person referred."""
    return [(b.extra["referee"], b.at) for b in boxes
            if b.key == "refer_external" and b.extra.get("referee")]
