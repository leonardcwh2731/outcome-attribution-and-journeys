"""The outcome scan: evidence -> stage (upgrade-only) -> journey -> momentum events."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from outcome_attribution.evidence import Evidence, Mailbox, gather_evidence
from outcome_attribution.journey.classifier import (
    ThreadMessage,
    append_only_merge,
    apply_trailing_state,
    classify_thread,
    merge_meeting,
)
from outcome_attribution.journey.taxonomy import Box, deal_flags
from outcome_attribution.llm import LLMClient
from outcome_attribution.models import Contact
from outcome_attribution.momentum import MomentumLog
from outcome_attribution.reply_stage import credit_first_reply
from outcome_attribution.stages import Stage, upgrade


@dataclass
class ContactState:
    """What we have stored about one suggested contact between scans."""

    stage: Stage = Stage.SUGGESTED
    reply_stage: Optional[str] = None
    journey: List[Box] = field(default_factory=list)
    journey_last_msg_id: str = ""
    notes: List[str] = field(default_factory=list)


def stage_from_evidence(ev: Evidence, journey: List[Box]) -> Stage:
    """The furthest stage the evidence proves.

    A contact already talking to the client when suggested stays SUGGESTED: what follows is
    their existing conversation, not a reconnection we earned. Replies and meetings need our
    outreach first. Referral, proposal and closed come from the journey.
    """
    if ev.already_talking or not ev.sends:
        return Stage.SUGGESTED
    stage = Stage.REACHED_OUT
    if ev.replies:
        stage = Stage.REPLIED
    if ev.meetings:
        stage = Stage.MEETING
    flags = deal_flags(journey)
    if flags["referral"]:
        stage = upgrade(stage, Stage.REFERRAL)
    if flags["proposal"]:
        stage = upgrade(stage, Stage.PROPOSAL)
    if flags["closed"]:
        stage = upgrade(stage, Stage.CLOSED)
    return stage


def thread_for(ev: Evidence, contact: Contact) -> List[ThreadMessage]:
    """The reconnection conversation: our sends and their genuine replies, in order."""
    msgs = sorted(ev.sends + ev.replies, key=lambda m: m.sent_at)
    return [
        ThreadMessage(m.id, m.day, "contact" if contact.owns(m.sender) else "client",
                      m.body)
        for m in msgs
    ]


class OutcomeScanner:
    """Runs the scan for one client's suggested contacts."""

    def __init__(self, mailbox: Mailbox, llm: LLMClient, log: MomentumLog) -> None:
        self.mailbox = mailbox
        self.llm = llm
        self.log = log

    def scan(self, contact: Contact, state: ContactState, now: datetime) -> ContactState:
        """Scan one contact and return its updated state. Never lowers the stored stage."""
        ev = gather_evidence(self.mailbox, contact)
        if ev.already_talking:
            note = f"live conversation on {ev.already_talking_since}: not a reconnection"
            if note not in state.notes:
                state.notes.append(note)
            return state

        if ev.replies:
            state.journey = self._update_journey(ev, contact, state, now)
        state.stage = upgrade(state.stage, stage_from_evidence(ev, state.journey))
        state.reply_stage = state.reply_stage or credit_first_reply(ev.sends, ev.replies)
        if ev.bounced and "bounced" not in state.notes:
            state.notes.append("bounced")
        self._record_momentum(contact, ev, now)
        return state

    def _update_journey(self, ev: Evidence, contact: Contact, state: ContactState,
                        now: datetime) -> List[Box]:
        thread = thread_for(ev, contact)
        newest = thread[-1].msg_id if thread else ""
        journey = state.journey
        if not journey or newest != state.journey_last_msg_id:
            rebuilt = classify_thread(thread, self.llm)  # one LLM call, only on new mail
            state.journey_last_msg_id = newest
            journey = (append_only_merge(journey, rebuilt, now.date()) if journey
                       else rebuilt)
        for event in ev.meetings:
            if event.start <= now:  # booked-but-not-yet-held meetings are not boxes yet
                journey = merge_meeting(journey, event.start.date(), event.online)
        return apply_trailing_state(journey, now.date())

    def _record_momentum(self, contact: Contact, ev: Evidence, now: datetime) -> None:
        if not ev.sends:
            return
        self.log.record(contact.pk, "reached_out", ev.sends[0].day, now)
        if ev.replies:
            self.log.record(contact.pk, "replied", ev.replies[0].day, now)
        if ev.meetings:
            booked = min(e.created_at for e in ev.meetings)
            self.log.record(contact.pk, "meeting", booked.date(), now)

    def scan_all(self, contacts: List[Contact], states: Dict[str, ContactState],
                 now: datetime) -> Dict[str, ContactState]:
        """Scan every contact, creating state for new ones."""
        for c in contacts:
            states[c.pk] = self.scan(c, states.get(c.pk, ContactState()), now)
        return states
