"""Synthetic payloads. All names and numbers are fictional (555 range)."""

AGENT_ID = "agent_synthetic_front_desk"


def transcription(conv_id="conv_syn_001", lead=True, lead_error=False, urgency="normal"):
    transcript = [
        {"role": "agent", "message": "Hi, you've reached Ray's line. This call is recorded."},
        {"role": "user", "message": "Hi, I'd like to book a showing for a condo."},
    ]
    if lead:
        transcript.append({
            "role": "agent", "message": "Got it, saving your details.",
            "tool_calls": [{"tool_name": "capture_front_desk_lead", "params_as_json":
                '{"conversation_id": "%s", "caller_name": "Test Caller", '
                '"callback_number": "+1 416 555 0100", "caller_type": "buyer", '
                '"reason_summary": "showing request", "urgency": "%s", "language": "en"}'
                % (conv_id, urgency)}],
            "tool_results": [{"tool_name": "capture_front_desk_lead",
                              "is_error": lead_error,
                              "result_value": "HTTP 404" if lead_error else "ok"}],
        })
    return {
        "type": "post_call_transcription",
        "event_timestamp": 1797000000,
        "data": {
            "agent_id": AGENT_ID, "conversation_id": conv_id, "status": "done",
            "transcript": transcript,
            "metadata": {"call_duration_secs": 64, "main_language": "en",
                         "phone_call": {"direction": "inbound",
                                        "external_number": "+14165550100"}},
            "analysis": {"call_successful": "success",
                         "transcript_summary": "Caller wants a condo showing."},
        },
    }


def initiation_failure(conv_id="conv_syn_fail", reason="[quota_exceeded] You've run out of credits."):
    return {
        "type": "call_initiation_failure",
        "event_timestamp": 1797000000,
        "data": {"agent_id": AGENT_ID, "conversation_id": conv_id,
                 "failure_reason": reason,
                 "metadata": {"phone_call": {"direction": "inbound",
                                             "external_number": "+14165550199"}}},
    }
