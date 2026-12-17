"""Turn an ElevenLabs post-call payload into a small, typed recap.

Tolerant by design: fields missing from the payload become None rather
than errors, because the payload is provider-controlled.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

LEAD_TOOL = "capture_front_desk_lead"
SUPPORTED_EVENTS = {"post_call_transcription", "call_initiation_failure"}


@dataclass
class CallRecap:
    event_type: str
    conversation_id: str | None
    agent_id: str | None
    status: str | None = None
    direction: str | None = None
    caller_number: str | None = None
    duration_secs: int | None = None
    call_successful: str | None = None
    summary: str | None = None
    language: str | None = None
    failure_reason: str | None = None
    lead: dict[str, Any] | None = None
    lead_tool_errors: list[str] = field(default_factory=list)
    turns: int = 0

    @property
    def needs_human(self) -> bool:
        """Calls Ray should hear about even if everything else worked."""
        if self.event_type == "call_initiation_failure":
            return True
        if self.lead_tool_errors:
            return True
        if self.event_type == "post_call_transcription" and self.turns >= 2 and not self.lead:
            return True  # a real conversation with no lead captured
        if self.lead and str(self.lead.get("urgency", "")).lower() in {"high", "urgent"}:
            return True
        return False

    @property
    def is_quota_or_billing(self) -> bool:
        r = (self.failure_reason or "").lower()
        return any(k in r for k in ("quota_exceeded", "payment_issue", "credits"))


def mask_number(num: str | None) -> str | None:
    if not num:
        return num
    digits = [c for c in num if c.isdigit()]
    return "***" + "".join(digits[-3:]) if len(digits) >= 4 else "***"


def _lead_from_transcript(transcript: list[dict]) -> tuple[dict | None, list[str]]:
    lead, errors = None, []
    for turn in transcript or []:
        for tc in turn.get("tool_calls") or []:
            if tc.get("tool_name") == LEAD_TOOL:
                params = tc.get("params_as_json")
                if isinstance(params, str):
                    import json
                    try:
                        params = json.loads(params)
                    except ValueError:
                        params = None
                if isinstance(params, dict):
                    lead = params
        for tr in turn.get("tool_results") or []:
            if tr.get("tool_name") == LEAD_TOOL and tr.get("is_error"):
                errors.append(str(tr.get("result_value"))[:200])
    return lead, errors


def parse(payload: dict[str, Any]) -> CallRecap:
    etype = payload.get("type") or "unknown"
    data = payload.get("data") or {}
    meta = data.get("metadata") or {}
    phone = meta.get("phone_call") or {}
    analysis = data.get("analysis") or {}

    failure = data.get("failure_reason") or (meta.get("error") or {}).get("reason")
    transcript = data.get("transcript") or []
    lead, lead_errors = _lead_from_transcript(transcript)

    return CallRecap(
        event_type=etype,
        conversation_id=data.get("conversation_id"),
        agent_id=data.get("agent_id"),
        status=data.get("status"),
        direction=phone.get("direction"),
        caller_number=mask_number(phone.get("external_number")),
        duration_secs=meta.get("call_duration_secs"),
        call_successful=analysis.get("call_successful"),
        summary=analysis.get("transcript_summary"),
        language=meta.get("main_language"),
        failure_reason=failure,
        lead=lead,
        lead_tool_errors=lead_errors,
        turns=sum(1 for t in transcript if (t.get("message") or "").strip()),
    )
