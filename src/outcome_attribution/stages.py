"""The ordered outcome stage model. Stages only ever move up during a scan."""

from __future__ import annotations

from enum import IntEnum


class Stage(IntEnum):
    """Furthest point a suggested contact has reached.

    Referral and proposal are sibling milestones after a meeting. They share one ladder so a
    contact always has a single "furthest stage" label; a proposal outranks a referral.
    """

    SUGGESTED = 0
    REACHED_OUT = 1
    REPLIED = 2
    MEETING = 3
    REFERRAL = 4
    PROPOSAL = 5
    CLOSED = 6

    @property
    def label(self) -> str:
        """Human label, e.g. 'Reached out'."""
        return self.name.replace("_", " ").capitalize()


EVIDENCE_LADDER = (Stage.SUGGESTED, Stage.REACHED_OUT, Stage.REPLIED, Stage.MEETING)
"""Stages provable from mailbox and calendar alone. Higher stages come from the journey."""


def upgrade(current: Stage, candidate: Stage) -> Stage:
    """Return the higher of two stages. A scan may add progress, never remove it."""
    return candidate if candidate > current else current
