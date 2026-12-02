"""Anthropic Claude adapter for the whole-thread journey classification.

Production uses Claude Sonnet for this pass: a smaller model truncated the end of long
threads. Key from ANTHROPIC_API_KEY; model overridable with ANTHROPIC_MODEL.
"""

from __future__ import annotations

import os
from typing import Optional

from outcome_attribution.adapters._http import request_json

MESSAGES_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-4-6"


def build_request(prompt: str, model: str) -> dict:
    """The Messages API request body for one classification."""
    return {"model": model, "max_tokens": 2000,
            "messages": [{"role": "user", "content": prompt}]}


class ClaudeSonnetLLM:
    """Implements `llm.LLMClient` with the Anthropic Messages API."""

    def __init__(self, model: Optional[str] = None, api_key: str = "") -> None:
        self._key = api_key or os.environ["ANTHROPIC_API_KEY"]
        self._model = model or os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL

    def complete(self, prompt: str) -> str:
        """Send one prompt and return the concatenated text blocks."""
        reply = request_json(
            "POST", MESSAGES_URL,
            {"x-api-key": self._key, "anthropic-version": "2023-06-01"},
            build_request(prompt, self._model),
        ) or {}
        return "".join(b.get("text", "") for b in reply.get("content", []))
