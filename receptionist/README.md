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

## Live health status

Not recorded here: this repository is public. Run `health.py` and keep its
output with the snapshot, outside git. Read every result as of the time it
was fetched. Configuration checks show the state at fetch time. Call
history only shows past calls, so it cannot prove that a call would connect
now.

## Repository history

* This branch had no receptionist code before this directory.
* `claude/ai-receptionist-phone-OYHNr` is an unrelated-history branch for a separate content dashboard. Its receptionist code went through three versions: Twilio + TTS turns, then an ElevenLabs post-call webhook (`884bc1d`), then Vapi (`8ea6c8b`, Aug 2026). **The newest code there targets Vapi, while this directory targets ElevenLabs.** Ray needs to pick one.
* Defects in the earlier ElevenLabs handler, fixed here:
  * It **failed open** when the secret was unset.
  * It ran the Claude summary and SMTP inside the webhook request. That is slow, and errors there count as webhook failures.
  * It relied only on `data_collection_results` for caller details.
  * It ignored `call_initiation_failure`, the event that reports calls which never started.

## Staged setup

Each stage has an exit check. Do not start a stage until the one before it passes.

0. **Decide.** Choose ElevenLabs or Vapi. Choose who hosts the receiver. Choose the alert channel. Owner messaging is handled in another session; this plan only produces a `CallRecap`.
1. **Billing.** In the dashboard, confirm billing is in good standing and check the credit balance and reset date. Set a low-credit alert. *Exit:* billing shows no issue and credits cover the expected call minutes.
2. **Receiver on staging.** Deploy `app.py` (or equivalent logic) at a staging HTTPS URL with its own HMAC secret. *Exit:* `/healthz` reports `secret_configured: true`, and unsigned or stale requests return 401.
3. **Signed test event.** Create a *new* staging webhook. Then call `POST /v1/workspace/webhooks/{id}/test`, which sends one signed sample and is never retried. *Exit:* 200, and the signature verifies. This confirms the header format, which could not be checked against the docs (see below).
4. **Agent tests.** Review `proposed_agent_tests.json` against the live prompt. Create the tests, attach them, and run them with `POST /v1/convai/agents/{id}/run-tests`; runs may use credits. *Exit:* all pass with `repeat_count` of 3 or more.
5. **Attach the webhook.** Point the Front Desk's post-call webhook at the verified receiver, either as an agent-level override or by updating the workspace webhook. Include `call_initiation_failure`. *Exit:* `health.py` shows `post_call_webhook PASS`.
6. **Controlled live call** (needs Ray's sign-off). Make one test call from a known phone. *Exit:* the conversation is `done`, the lead tool returns OK, one recap with a masked number is produced, and the Twilio log matches.
7. **Monitor.** Run `health.py` daily and alert on any FAIL. Re-check after every agent edit, because tests run on the main branch.

## Before going live

- [ ] Billing and credits are healthy, and a low-balance alert exists
- [ ] Twilio call logs agree with ElevenLabs conversation history for the same period
- [ ] The number's Twilio voice URL still points to ElevenLabs. Read-only check, coordinated with the phone-inventory session.
- [ ] The post-call webhook is enabled, HMAC-verified and attached, and the signed test event passes
- [ ] The lead tool endpoint is reachable, authenticated and stores leads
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
