"""HMAC verification for ElevenLabs post-call webhooks.

Header format assumed: ``ElevenLabs-Signature: t=<unix>,v0=<hex>`` where
v0 = HMAC-SHA256(secret, f"{t}.{raw_body}"). This matches the earlier
repo implementation; confirm it against a signed test event
(POST /v1/workspace/webhooks/{id}/test) before going live.

Unlike the earlier implementation, a missing secret FAILS CLOSED.
"""

from __future__ import annotations

import hashlib
import hmac
import time

DEFAULT_TOLERANCE_SECS = 30 * 60


class SignatureError(Exception):
    pass


def sign(secret: str, body: bytes, timestamp: int | None = None) -> str:
    """Build a header value. Used by the synthetic tests only."""
    ts = int(time.time()) if timestamp is None else int(timestamp)
    mac = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256)
    return f"t={ts},v0={mac.hexdigest()}"


def verify(secret: str, body: bytes, header: str | None,
           now: float | None = None,
           tolerance: int = DEFAULT_TOLERANCE_SECS) -> None:
    if not secret:
        raise SignatureError("webhook secret not configured")
    if not header:
        raise SignatureError("missing signature header")
    parts = dict(p.strip().split("=", 1) for p in header.split(",") if "=" in p)
    ts_raw, sig = parts.get("t"), parts.get("v0")
    if not ts_raw or not sig:
        raise SignatureError("malformed signature header")
    try:
        ts = int(ts_raw)
    except ValueError as e:
        raise SignatureError("bad timestamp") from e
    now = time.time() if now is None else now
    if abs(now - ts) > tolerance:
        raise SignatureError("timestamp outside tolerance")
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + body,
                        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise SignatureError("signature mismatch")
