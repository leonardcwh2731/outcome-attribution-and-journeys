"""The naive detector this package replaces. Kept only to show what it over-counts."""

from __future__ import annotations

from outcome_attribution.evidence import Mailbox
from outcome_attribution.models import Contact
from outcome_attribution.stages import Stage


def naive_stage(mailbox: Mailbox, contact: Contact) -> Stage:
    """Any message touching the contact after the suggestion counts as outreach; any
    message from them counts as a reply; any calendar event with them counts as a meeting.

    This is how a mailbox search like `from:x OR to:x` behaves, and it is wrong: the search
    matches Cc, drafts, out-of-office replies, bounces and standing meetings.
    """
    after = [m for m in mailbox.messages_involving(contact.emails)
             if m.day >= contact.suggested_on]
    stage = Stage.SUGGESTED
    if after:
        stage = Stage.REACHED_OUT
    if any(contact.owns(m.sender) for m in after):
        stage = Stage.REPLIED
    if mailbox.events_with(contact.emails):
        stage = Stage.MEETING
    return stage
