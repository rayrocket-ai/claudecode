"""FastAPI receiver for the ElevenLabs post-call webhook (prototype).

Design rules, each one fixing something seen in the earlier code or the
live audit:
  * Fail closed when the secret is missing (earlier code returned True).
  * Return 200 fast and do slow work (summaries, alerts) out of band;
    a slow or 4xx/5xx endpoint is what gets a webhook auto-disabled.
  * Idempotent on conversation_id, so provider retries never double-alert.
  * call_initiation_failure is an ALERT, not noise: that is how the
    quota_exceeded / payment_issue outages show up.
  * The Notifier is injected. The default one only records to memory;
    no email/SMS/WhatsApp is sent by this package.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Callable, Protocol

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import parsing, signing

log = logging.getLogger("receptionist")


class Notifier(Protocol):
    def __call__(self, recap: parsing.CallRecap) -> None: ...


class RecordingNotifier:
    """Test/dry-run notifier: keeps recaps in memory, sends nothing."""

    def __init__(self) -> None:
        self.sent: list[parsing.CallRecap] = []

    def __call__(self, recap: parsing.CallRecap) -> None:
        self.sent.append(recap)


def create_app(secret: str | None = None,
               notifier: Notifier | None = None,
               expected_agent_id: str | None = None,
               clock: Callable[[], float] | None = None) -> FastAPI:
    secret = os.getenv("ELEVENLABS_WEBHOOK_SECRET", "") if secret is None else secret
    expected_agent_id = expected_agent_id or os.getenv("FRONT_DESK_AGENT_ID") or None
    notifier = notifier or RecordingNotifier()
    seen: set[str] = set()

    app = FastAPI(title="Ray Front Desk webhook (prototype)")
    app.state.notifier = notifier
    app.state.seen = seen

    @app.get("/healthz")
    def healthz():
        return {"ok": True, "secret_configured": bool(secret)}

    @app.post("/elevenlabs/post-call")
    async def post_call(request: Request):
        raw = await request.body()
        try:
            signing.verify(secret, raw, request.headers.get("elevenlabs-signature"),
                           now=clock() if clock else None)
        except signing.SignatureError as e:
            log.warning("rejected webhook: %s", e)
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)

        try:
            payload = json.loads(raw)
        except ValueError:
            return JSONResponse({"ok": False, "error": "bad json"}, status_code=400)

        etype = payload.get("type")
        if etype not in parsing.SUPPORTED_EVENTS:
            # e.g. post_call_audio: acknowledge so the webhook stays healthy.
            return {"ok": True, "ignored": etype}

        recap = parsing.parse(payload)
        if expected_agent_id and recap.agent_id and recap.agent_id != expected_agent_id:
            return {"ok": True, "ignored": "other_agent"}

        key = f"{etype}:{recap.conversation_id}"
        if recap.conversation_id and key in seen:
            return {"ok": True, "duplicate": True}
        if recap.conversation_id:
            seen.add(key)

        try:
            notifier(recap)
        except Exception:  # never let a notifier bug 5xx the provider
            log.exception("notifier failed for %s", recap.conversation_id)
        return {"ok": True, "needs_human": recap.needs_human}

    return app
