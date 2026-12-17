import json

import pytest
from fastapi.testclient import TestClient

from receptionist import parsing, signing
from receptionist.app import RecordingNotifier, create_app
from receptionist.fixtures import synthetic as syn

SECRET = "whsec_synthetic_only"
NOW = 1797000000


def post(client, payload, secret=SECRET, ts=NOW, header=None):
    body = json.dumps(payload).encode()
    h = header if header is not None else signing.sign(secret, body, ts)
    return client.post("/elevenlabs/post-call", content=body,
                       headers={"ElevenLabs-Signature": h, "content-type": "application/json"})


@pytest.fixture()
def ctx():
    n = RecordingNotifier()
    app = create_app(secret=SECRET, notifier=n, expected_agent_id=syn.AGENT_ID, clock=lambda: NOW)
    return TestClient(app), n


def test_valid_transcription_is_accepted_and_recapped(ctx):
    client, n = ctx
    r = post(client, syn.transcription())
    assert r.status_code == 200 and r.json()["ok"]
    recap = n.sent[0]
    assert recap.lead["caller_name"] == "Test Caller"
    assert recap.caller_number == "***100"          # masked
    assert not recap.needs_human


def test_missing_secret_fails_closed():
    client = TestClient(create_app(secret="", clock=lambda: NOW))
    assert post(client, syn.transcription()).status_code == 401


@pytest.mark.parametrize("header", ["", "garbage", "t=abc,v0=00", f"t={NOW},v0=" + "0" * 64])
def test_bad_signatures_rejected(ctx, header):
    client, n = ctx
    assert post(client, syn.transcription(), header=header).status_code == 401
    assert n.sent == []


def test_wrong_secret_rejected(ctx):
    client, _ = ctx
    assert post(client, syn.transcription(), secret="other").status_code == 401


def test_stale_timestamp_rejected(ctx):
    client, _ = ctx
    assert post(client, syn.transcription(), ts=NOW - 31 * 60).status_code == 401


def test_tampered_body_rejected(ctx):
    client, _ = ctx
    body = json.dumps(syn.transcription()).encode()
    h = signing.sign(SECRET, body, NOW)
    r = client.post("/elevenlabs/post-call", content=body.replace(b"Test Caller", b"Evil"),
                    headers={"ElevenLabs-Signature": h})
    assert r.status_code == 401


def test_retries_are_idempotent(ctx):
    client, n = ctx
    for _ in range(3):
        assert post(client, syn.transcription("conv_dup")).status_code == 200
    assert len(n.sent) == 1


def test_quota_failure_alerts(ctx):
    client, n = ctx
    r = post(client, syn.initiation_failure())
    assert r.json()["needs_human"] is True
    assert n.sent[0].is_quota_or_billing


def test_payment_issue_is_billing(ctx):
    client, n = ctx
    post(client, syn.initiation_failure(reason="[payment_issue] Update your billing"))
    assert n.sent[0].is_quota_or_billing


def test_conversation_without_lead_needs_human(ctx):
    client, n = ctx
    post(client, syn.transcription("conv_nolead", lead=False))
    assert n.sent[0].needs_human


def test_lead_tool_error_needs_human(ctx):
    client, n = ctx
    post(client, syn.transcription("conv_err", lead_error=True))
    assert n.sent[0].lead_tool_errors == ["HTTP 404"]
    assert n.sent[0].needs_human


def test_urgent_lead_needs_human(ctx):
    client, n = ctx
    post(client, syn.transcription("conv_urgent", urgency="high"))
    assert n.sent[0].needs_human


def test_audio_and_other_agent_events_acknowledged_not_processed(ctx):
    client, n = ctx
    assert post(client, {"type": "post_call_audio", "data": {}}).json()["ignored"] == "post_call_audio"
    other = syn.transcription("conv_other")
    other["data"]["agent_id"] = "agent_someone_else"
    assert post(client, other).json()["ignored"] == "other_agent"
    assert n.sent == []


def test_notifier_crash_still_returns_200():
    def boom(_):
        raise RuntimeError("smtp down")
    client = TestClient(create_app(secret=SECRET, notifier=boom, clock=lambda: NOW))
    assert post(client, syn.transcription()).status_code == 200


def test_bad_json_after_valid_signature(ctx):
    client, _ = ctx
    body = b"{not json"
    r = client.post("/elevenlabs/post-call", content=body,
                    headers={"ElevenLabs-Signature": signing.sign(SECRET, body, NOW)})
    assert r.status_code == 400


def test_parse_tolerates_empty_payload():
    recap = parsing.parse({})
    assert recap.event_type == "unknown" and recap.conversation_id is None
