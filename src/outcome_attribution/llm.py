"""LLM interface, a deterministic mock, an optional Anthropic adapter, and safe JSON parsing."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Protocol


class LLMClient(Protocol):
    """Anything that turns a prompt into text."""

    def complete(self, prompt: str) -> str:
        """Return the model's reply to `prompt`."""


def extract_last_json(text: str) -> Optional[Dict[str, Any]]:
    """Return the LAST complete top-level JSON object in `text`, or None.

    Models sometimes answer, reconsider in prose, then answer again. A greedy regex spans both
    objects and fails to parse; the first object is the draft the model rejected. So every
    candidate is decoded with a real JSON decoder and the scan resumes after it, which also
    keeps nested objects from being mistaken for the answer.
    """
    decoder = json.JSONDecoder()
    found: Optional[Dict[str, Any]] = None
    i = 0
    while True:
        start = text.find("{", i)
        if start < 0:
            return found
        try:
            value, end = decoder.raw_decode(text, start)
        except ValueError:
            i = start + 1
            continue
        if isinstance(value, dict):
            found = value
        i = end


_LINE = re.compile(r"^\[(\d+)\] (\S+) \| (client|contact) \| (.*)$")

# Keyword rules for the mock. Order matters: the first rule that matches wins.
# (actor, any-of keywords, phase key)
_MOCK_RULES = (
    ("contact", ("went with another", "another vendor", "decided to go with"), "deal_lost"),
    ("contact", ("we're in", "approved", "let's do it"), "deal_won"),
    ("contact", ("discount", "bring the price", "budget is tight"), "asks_for_discount"),
    ("contact", ("introduce you", "you should talk to", "looping in"), "refer_external"),
    ("client", ("revised proposal", "updated quote", "revised quote"), "sent_revised_proposal"),
    ("client", ("ballpark", "rough range"), "shared_estimate"),
    ("client", ("proposal", "quote attached", "estimate attached"), "sent_proposal"),
    ("contact", ("not the right time", "next quarter", "circle back later"), "not_right_time"),
    ("any", ("great meeting", "great chatting today", "thanks for the call"), "meeting_held"),
    ("any", ("next week", "grab time", "calendar invite", "does tuesday"), "scheduling"),
)
_SMALL_TALK = ("happy holidays", "happy new year", "merry christmas")


class MockLLM:
    """Deterministic stand-in for the journey classifier model.

    It reads the numbered message lines out of the prompt and labels each with keyword rules,
    returning the same JSON shape a real model is asked for. `calls` counts invocations so
    tests can prove a whole thread is classified in one pass.
    """

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, prompt: str) -> str:
        """Classify every message line in the prompt and return phases as JSON."""
        self.calls += 1
        phases: List[Dict[str, Any]] = []
        seen_contact = False
        for line in prompt.splitlines():
            m = _LINE.match(line.strip())
            if not m:
                continue
            idx, actor, raw = int(m.group(1)), m.group(3), m.group(4)
            text = raw.lower()
            key = self._label(actor, text, seen_contact)
            if actor == "contact":
                seen_contact = True
            if key:
                phases.append({"key": key, "start": idx, "end": idx, "summary": _summary(raw)})
        return json.dumps({"phases": phases})

    @staticmethod
    def _label(actor: str, text: str, seen_contact: bool) -> Optional[str]:
        if any(s in text for s in _SMALL_TALK):
            return None
        if actor == "contact" and not seen_contact:
            return "reply"
        for rule_actor, words, key in _MOCK_RULES:
            if rule_actor in (actor, "any") and any(w in text for w in words):
                return key
        return None


def _summary(text: str, max_words: int = 14) -> str:
    words = text.split()
    short = " ".join(words[:max_words]).rstrip(".,;:!?")
    return (short[:1].upper() + short[1:] + ".") if short else ""


class AnthropicLLM:
    """Optional real adapter. Used only when ANTHROPIC_API_KEY is set."""

    def __init__(self, model: Optional[str] = None) -> None:
        import anthropic  # imported lazily so the package installs without it

        self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._model = model or os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6")

    def complete(self, prompt: str) -> str:
        """Send one prompt and return the text reply."""
        reply = self._client.messages.create(
            model=self._model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(getattr(block, "text", "") for block in reply.content)


def default_llm() -> LLMClient:
    """The Anthropic adapter when a key is configured, otherwise the mock."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return AnthropicLLM()
    return MockLLM()
