# Ray AI Front Desk: verification and staged setup

An isolated prototype and runbook for the ElevenLabs "AI Front Desk" agent.
Nothing here places calls, changes phone routing, sends messages or writes to
ElevenLabs. It is not wired into the bot or the dashboard, and the root
test suite (`pytest tests/`) does not collect it.

## What's here

| File | Purpose |
|---|---|
| `signing.py` | HMAC check for the post-call webhook. Fails closed when no secret is set. |
| `parsing.py` | Turns a post-call payload into a `CallRecap`, masks the caller number, and flags calls that `needs_human`. |
| `app.py` | FastAPI receiver at `POST /elevenlabs/post-call`. Verifies, dedupes, returns 200 fast and hands the recap to an injected notifier. The default notifier sends nothing. |
| `health.py` | Read-only health check over GET snapshots, with a non-zero exit code on any FAIL. |
| `proposed_agent_tests.json` | Seven proposed ElevenLabs agent tests: five LLM-response, two tool-call. Not created yet. |
| `tests/` | 23 synthetic tests using fictional 555 numbers. |

```bash
pip install -r requirements-dev.txt        # fastapi + httpx + pytest
python -m pytest receptionist/tests -q
python -m receptionist.health --fetch /tmp/fd-snap <FRONT_DESK_AGENT_ID>   # GETs only
```

Keep snapshots out of git. They hold caller transcripts and phone numbers.

## Health check of the live account (2026-12-17, read-only)

| Check | Result |
|---|---|
| Inbound number on the Front Desk | PASS: one Twilio number (imported) |
| Post-call webhook | **FAIL**: the workspace webhook is auto-disabled. Its last error was HTTP 404, on 2026-08-03. The agent has no override, so post-call events go nowhere. A second, enabled HMAC webhook (an n8n WhatsApp alert) exists but is not attached as a post-call webhook. |
| Attached tests | **FAIL**: 0 |
| Data collection / evaluation criteria | WARN: none. Structured caller data comes only from the `capture_front_desk_lead` webhook tool. |
| Lead tool | PASS (present). It returned OK on the recent calls sampled. It points at the same host whose post-call route returned 404. Its auth is a static header secret, not HMAC. |
| Latest call | **FAIL**: 2026-10-26, 52 days ago. It failed with `[quota_exceeded] You've run out of credits`. |
| Recent failures | **FAIL**: 6 of the last 30 calls never started. 5 were `payment_issue` (Sep 24 to Oct 4) and 1 was `quota_exceeded` (Oct 26). Callers heard nothing useful. |
| Credits / subscription | UNKNOWN: the connected API key lacks `user_read` |
| Recording | PASS: the greeting discloses recording. Retention is `-1` (default/unlimited), so a retention policy still needs a decision. |

Two things cannot be told apart from ElevenLabs alone: "no one has called since Oct 26" and "calls stop before reaching ElevenLabs". Twilio's call logs for the number would show which.

## Repository history

* This branch had no receptionist code before this directory.
* `claude/ai-receptionist-phone-OYHNr` is an unrelated-history branch for a separate content dashboard. Its receptionist code went through three versions: Twilio + TTS turns, then an ElevenLabs post-call webhook (`884bc1d`), then Vapi (`8ea6c8b`, Aug 2026). **The live account runs ElevenLabs, but the newest code targets Vapi.** Ray needs to pick one.
* Defects in the earlier ElevenLabs handler, fixed here:
  * It **failed open** when the secret was unset.
  * It ran the Claude summary and SMTP inside the webhook request. That is slow, and errors there count as webhook failures.
  * It read fields from `data_collection_results`, which the live agent does not configure.
  * It ignored `call_initiation_failure`, which is how outages caused by billing problems would surface.

## Staged setup

Each stage has an exit check. Do not start a stage until the one before it passes.

0. **Decide.** Choose ElevenLabs or Vapi. Choose who owns the receiver: the Hetzner server, or n8n. Choose the alert channel. Owner messaging is handled in another session; this plan only produces a `CallRecap`.
1. **Billing.** In the dashboard, clear the payment issue and confirm the credit balance and reset date. Set a low-credit alert. *Exit:* billing shows no issue and credits cover the expected call minutes.
2. **Receiver on staging.** Deploy `app.py` (or the same logic in n8n) at a staging HTTPS URL with its own HMAC secret. *Exit:* `/healthz` reports `secret_configured: true`, and unsigned or stale requests return 401.
3. **Signed test event.** Create a *new* staging webhook. Then call `POST /v1/workspace/webhooks/{id}/test`, which sends one signed sample and is never retried. *Exit:* 200, and the signature verifies. This confirms the header format, which could not be checked against the docs (see below).
4. **Agent tests.** Review `proposed_agent_tests.json` against the live prompt. Create the tests, attach them, and run them with `POST /v1/convai/agents/{id}/run-tests`; runs may use credits. *Exit:* all pass with `repeat_count` of 3 or more.
5. **Attach the webhook.** Point the Front Desk's post-call webhook at the verified receiver, either as an agent-level override or by re-enabling the workspace webhook. Include `call_initiation_failure`. *Exit:* `health.py` shows `post_call_webhook PASS`.
6. **Controlled live call** (needs Ray's sign-off). Make one test call from a known phone. *Exit:* the conversation is `done`, the lead tool returns OK, one recap with a masked number is produced, and the Twilio log matches.
7. **Monitor.** Run `health.py` daily and alert on any FAIL. Re-check after every agent edit, because tests run on the main branch.

## Before going live

- [ ] Billing and credits are healthy, and a low-balance alert exists
- [ ] Twilio call logs show inbound calls reaching ElevenLabs after Oct 26 (or none were placed)
- [ ] The number's Twilio voice URL still points to ElevenLabs. Read-only check, coordinated with the phone-inventory session.
- [ ] The post-call webhook is enabled, HMAC-verified and attached, and the signed test event passes
- [ ] The lead tool endpoint is reachable, authenticated and stores leads. Check its 404 history.
- [ ] Agent tests are attached and passing
- [ ] Retention, recording and consent policy is decided, including PIPEDA and the caller-notice wording
- [ ] Fallback when ElevenLabs refuses a call: confirm what the caller hears and whether Twilio can fail over to voicemail
- [ ] One controlled live call has passed end to end

## Not verified

* **ElevenLabs docs:** elevenlabs.io is blocked by this session's network policy. Endpoint and schema facts here come from the provider's own OpenAPI spec (`api.elevenlabs.io/openapi.json`). Four facts were taken from the earlier code and are unconfirmed:
  * the `ElevenLabs-Signature: t=…,v0=…` header format
  * the `call_initiation_failure` payload fields
  * the retry policy
  * the auto-disable rule
* The legacy `simulate-conversation` endpoint is marked deprecated for removal on 31 Oct 2026. Use `agent-testing` and `run-tests` instead.
