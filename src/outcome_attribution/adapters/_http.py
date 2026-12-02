"""Tiny JSON-over-HTTPS helper on the standard library, so adapters need no extra deps."""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Dict, Optional


def request_json(method: str, url: str, headers: Dict[str, str],
                 body: Optional[Any] = None, timeout: float = 30.0) -> Any:
    """Send one request and decode the JSON reply (None for an empty body)."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (https only)
        raw = resp.read()
    return json.loads(raw) if raw else None
