"""Turn a reconnection thread into an ordered list of phase boxes, in one LLM pass."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Sequence

from outcome_attribution.journey.taxonomy import (
    CLASSIFIABLE_KEYS,
    MEETING_KEYS,
    PHASES,
    TRAILING_KEYS,
    Box,
)
from outcome_attribution.llm import LLMClient, extract_last_json


@dataclass(frozen=True)
class ThreadMessage:
    """One message as the classifier sees it."""

    msg_id: str
    day: date
    actor: str  # "client" or "contact"
    text: str


# example prompt, simplified
_PROMPT = """You are mapping how a business relationship unfolded over email.
Classify the WHOLE conversation below into ordered phases. One phase per real-world event.
Skip small talk. The first phase is the contact's first genuine reply.
Allowed phase keys: {keys}
For refer_external, add "referee": the referred person's email address, copied exactly.
Return JSON only: {{"phases": [{{"key": "...", "start": <msg index>, "end": <msg index>,
"summary": "<one sentence, at most 14 words>"}}]}}

Messages:
{messages}
"""


def build_prompt(messages: Sequence[ThreadMessage]) -> str:
    """Render the single whole-thread prompt."""
    lines = "\n".join(
        f"[{i}] {m.day.isoformat()} | {m.actor} | {' '.join(m.text.split())}"
        for i, m in enumerate(messages)
    )
    return _PROMPT.format(keys=", ".join(sorted(CLASSIFIABLE_KEYS)), messages=lines)


def classify_thread(messages: Sequence[ThreadMessage], llm: LLMClient) -> List[Box]:
    """Classify the whole thread in ONE call and return real (non-trailing) boxes.

    The model proposes phases; code enforces the rules a prompt cannot be trusted to keep:
    known keys only, valid index ranges, the path opens on the first contact reply, one box
    per phase, and "conversation ended" at most once and last.
    """
    if not messages:
        return []
    parsed = extract_last_json(llm.complete(build_prompt(messages))) or {}
    raw = parsed.get("phases") if isinstance(parsed.get("phases"), list) else []

    first_reply = next((i for i, m in enumerate(messages) if m.actor == "contact"), None)
    if first_reply is None:
        return []

    boxes: List[Box] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        start, end = item.get("start"), item.get("end", item.get("start"))
        if key not in CLASSIFIABLE_KEYS or not _valid_range(start, end, len(messages)):
            continue
        if start < first_reply:
            continue  # the client's reconnection email is the outreach, not a phase
        _add_box(boxes, key, messages[start].day, messages[end].day, str(item.get("summary", "")))
        referee = _verified_referee(item, messages[start : end + 1])
        if key == "refer_external" and referee:
            boxes[-1].extra["referee"] = referee

    if not boxes or boxes[0].key != "reply":
        opener = messages[first_reply]
        boxes[:] = [b for b in boxes if b.key != "reply"]
        boxes.insert(0, Box(key="reply", at=opener.day.isoformat(),
                            summary="Replied to the outreach."))
    _keep_single_ending(boxes)
    return boxes


def _verified_referee(item: dict, span: Sequence[ThreadMessage]) -> str:
    """The referee address, only if it appears verbatim in a contact message of the phase.

    A model can invent a plausible address. An address nobody wrote is never trusted.
    """
    raw = str(item.get("referee") or "").strip().lower()
    if "@" not in raw:
        return ""
    found = any(m.actor == "contact" and raw in m.text.lower() for m in span)
    return raw if found else ""


def _valid_range(start: object, end: object, n: int) -> bool:
    return (
        isinstance(start, int) and isinstance(end, int) and 0 <= start <= end < n
    )


def _add_box(boxes: List[Box], key: str, start: date, end: date, summary: str) -> None:
    """Append a box, folding repeats so one real-world event is one box."""
    spec = PHASES[key]
    target: Optional[Box] = None
    if boxes and boxes[-1].key == key:
        target = boxes[-1]
    elif spec.once:
        target = next((b for b in boxes if b.key == key), None)
    if target is not None:
        target.at_end = max(target.at_end or target.at, end.isoformat())
        return
    boxes.append(Box(key=key, at=start.isoformat(),
                     at_end=end.isoformat() if end != start else "", summary=summary))


def _keep_single_ending(boxes: List[Box]) -> None:
    """Drop any 'conversation ended' that is not the final box."""
    for i in range(len(boxes) - 2, -1, -1):
        if boxes[i].key == "conversation_ended":
            del boxes[i]


def merge_meeting(boxes: List[Box], meeting_day: date, online: bool) -> List[Box]:
    """Insert a calendar meeting the emails never mentioned, at its place in time.

    Many meetings are booked in the calendar and simply happen, with no email about them.
    Without this the held meeting would vanish from the chart. No-op if a held-meeting box
    already exists.
    """
    if any(b.key in MEETING_KEYS for b in boxes):
        return list(boxes)
    new = Box(
        key="online_meeting" if online else "offline_meeting",
        at=meeting_day.isoformat(),
        summary="Meeting held (from the calendar).",
    )
    real = [b for b in boxes if b.key not in TRAILING_KEYS]
    trailing = [b for b in boxes if b.key in TRAILING_KEYS]
    pos = next((i for i, b in enumerate(real) if b.at > new.at), len(real))
    return real[:pos] + [new] + real[pos:] + trailing


def apply_trailing_state(boxes: List[Box], today: date) -> List[Box]:
    """End the chart on who we are waiting for.

    Client spoke last -> waiting on the contact. Contact spoke last -> the client owes a
    reply. A resolved conversation (ended, won, lost) needs no trailing box, and an
    operator-set "follow up later" is never replaced.
    """
    real = [b for b in boxes if b.key not in TRAILING_KEYS]
    kept = [b for b in boxes if b.key == "follow_up_later"]
    if kept:
        return real + kept[-1:]
    if not real or real[-1].key in {"conversation_ended", "deal_won", "deal_lost"}:
        return real
    last = real[-1]
    key = "pend_contact_reply" if last.actor == "client" else "pend_client_reply"
    waiting_since = last.at_end or last.at
    days = (today - date.fromisoformat(waiting_since)).days
    who = "their reply" if key == "pend_contact_reply" else "a reply from the client"
    return real + [Box(key=key, at=waiting_since, at_end=today.isoformat(),
                       summary=f"Awaiting {who} for {days} days.")]


def append_only_merge(stored: List[Box], rebuilt: List[Box], today: date) -> List[Box]:
    """Add newly found phases to a stored chart without touching what is already there.

    Once a journey exists the operator owns it: they may relabel, rewrite or delete boxes.
    An automatic refresh may only ADD boxes, at the end, before the trailing state. A rebuilt
    box counts as new only if no stored box has the same (phase, start day).
    """
    real = [b for b in stored if b.key not in TRAILING_KEYS]
    known = {b.identity for b in real}
    last_day = max((b.at for b in real), default="")
    present_once = {b.key for b in real if PHASES[b.key].once}
    additions = [
        b for b in rebuilt
        if b.identity not in known and b.at >= last_day and b.key not in present_once
    ]
    operator_trailing = [b for b in stored if b.key == "follow_up_later"]
    return apply_trailing_state(real + additions + operator_trailing, today)
