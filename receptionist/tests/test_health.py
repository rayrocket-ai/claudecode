import json

from receptionist import health

NOW = 1797000000
DAY = 86400


def snapshot(tmp_path, *, disabled=False, tests=0, last_status="done", last_age_days=1,
             failure_reason=None):
    agent = {
        "agent_id": "agent_x",
        "phone_numbers": [{"provider": "twilio", "supports_inbound": True}],
        "conversation_config": {"agent": {
            "first_message": "Hi, this call is recorded.",
            "prompt": {"tools": [{"name": "capture_front_desk_lead"}]}}},
        "platform_settings": {
            "workspace_overrides": {"webhooks": {"post_call_webhook_id": None}},
            "testing": {"attached_tests": [{"test_id": f"t{i}"} for i in range(tests)]},
            "data_collection": {"caller_name": {}}, "evaluation": {"criteria": []},
            "privacy": {"record_voice": True, "retention_days": -1}},
    }
    (tmp_path / "agent.json").write_text(json.dumps(agent))
    (tmp_path / "settings.json").write_text(json.dumps({"webhooks": {"post_call_webhook_id": "wh1"}}))
    (tmp_path / "webhooks.json").write_text(json.dumps({"webhooks": [{
        "webhook_id": "wh1", "name": "ops", "auth_type": "hmac",
        "is_disabled": disabled, "is_auto_disabled": disabled,
        "most_recent_failure_error_code": 404 if disabled else None,
        "most_recent_failure_timestamp": NOW - 10 * DAY if disabled else None}]}))
    (tmp_path / "conversations.json").write_text(json.dumps({"conversations": [
        {"agent_id": "agent_x", "conversation_id": "c1", "status": last_status,
         "start_time_unix_secs": NOW - last_age_days * DAY}]}))
    if failure_reason:
        (tmp_path / "conv_c1.json").write_text(json.dumps({"metadata": {"error": {"reason": failure_reason}}}))
    return {c.name: c for c in health.evaluate(tmp_path, NOW)}


def test_healthy_snapshot(tmp_path):
    r = snapshot(tmp_path, tests=3)
    assert all(r[k].status == health.PASS for k in
               ("phone_number_assigned", "post_call_webhook", "attached_tests",
                "latest_call", "failed_calls", "recording_disclosure"))


def test_audit_like_snapshot_fails(tmp_path):
    r = snapshot(tmp_path, disabled=True, tests=0, last_status="failed", last_age_days=52,
                 failure_reason="[quota_exceeded] You've run out of credits.")
    assert r["post_call_webhook"].status == health.FAIL and "404" in r["post_call_webhook"].detail
    assert r["attached_tests"].status == health.FAIL
    assert r["latest_call"].status == health.FAIL
    assert "quota_exceeded x1" in r["failed_calls"].detail


def test_quiet_line_warns(tmp_path):
    assert snapshot(tmp_path, tests=1, last_age_days=30)["latest_call"].status == health.WARN


def test_main_exit_code(tmp_path):
    snapshot(tmp_path, disabled=True)
    assert health.main([str(tmp_path), "--now", str(NOW)]) == 1
