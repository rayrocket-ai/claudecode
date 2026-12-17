"""Read-only health check for the ElevenLabs Front Desk.

Evaluates JSON snapshots of four read-only GET endpoints:
  agent.json          GET /v1/convai/agents/{agent_id}
  settings.json       GET /v1/convai/settings
  webhooks.json       GET /v1/workspace/webhooks
  conversations.json  GET /v1/convai/conversations?agent_id=...&page_size=30
  conv_<id>.json      GET /v1/convai/conversations/{id}  (optional, for failures)

Usage:
  python -m receptionist.health SNAPSHOT_DIR [--now UNIX]
  python -m receptionist.health --fetch SNAPSHOT_DIR AGENT_ID   # GETs only

It never writes to ElevenLabs. --fetch uses ELEVENLABS_API_KEY if set
(in this cloud session the proxy injects it).
"""

from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

PASS, WARN, FAIL, UNKNOWN = "PASS", "WARN", "FAIL", "UNKNOWN"
DAY = 86400


@dataclass
class Check:
    name: str
    status: str
    detail: str


def _load(d: Path, name: str):
    p = d / name
    return json.loads(p.read_text()) if p.exists() else None


def evaluate(d: Path, now: float | None = None) -> list[Check]:
    now = now or time.time()
    agent = _load(d, "agent.json") or {}
    settings = _load(d, "settings.json") or {}
    hooks = (_load(d, "webhooks.json") or {}).get("webhooks", [])
    convs = (_load(d, "conversations.json") or {}).get("conversations", [])
    ps = agent.get("platform_settings") or {}
    out: list[Check] = []

    # 1. Phone number attached and inbound-capable
    nums = agent.get("phone_numbers") or []
    inbound = [n for n in nums if n.get("supports_inbound")]
    out.append(Check("phone_number_assigned", PASS if inbound else FAIL,
                     f"{len(inbound)} inbound number(s) assigned "
                     f"({', '.join(sorted({n.get('provider','?') for n in nums})) or 'none'})"))

    # 2. Post-call webhook resolves to an enabled webhook
    override = ((ps.get("workspace_overrides") or {}).get("webhooks") or {}).get("post_call_webhook_id")
    ws_id = (settings.get("webhooks") or {}).get("post_call_webhook_id")
    hook_id = override or ws_id
    hook = next((h for h in hooks if h.get("webhook_id") == hook_id), None)
    if not hook_id:
        out.append(Check("post_call_webhook", FAIL, "no post-call webhook configured"))
    elif not hook:
        out.append(Check("post_call_webhook", FAIL, f"configured id {hook_id} not found"))
    elif hook.get("is_disabled") or hook.get("is_auto_disabled"):
        last = hook.get("most_recent_failure_timestamp")
        age = f", last failure {int((now - last) / DAY)}d ago" if last else ""
        out.append(Check("post_call_webhook", FAIL,
                         f"'{hook.get('name')}' disabled (auto={hook.get('is_auto_disabled')}, "
                         f"last error HTTP {hook.get('most_recent_failure_error_code')}{age})"))
    else:
        out.append(Check("post_call_webhook",
                         PASS if hook.get("auth_type") == "hmac" else WARN,
                         f"'{hook.get('name')}' enabled, auth={hook.get('auth_type')}"))

    # 3. Attached tests
    attached = (ps.get("testing") or {}).get("attached_tests") or []
    out.append(Check("attached_tests", PASS if attached else FAIL,
                     f"{len(attached)} test(s) attached"))

    # 4. Structured outputs Ray depends on
    dc = ps.get("data_collection") or {}
    crit = (ps.get("evaluation") or {}).get("criteria") or []
    out.append(Check("data_collection", PASS if dc else WARN,
                     f"{len(dc)} data-collection field(s); {len(crit)} evaluation criteria"))

    # 5. Lead-capture tool present
    tools = [t.get("name") for t in
             ((agent.get("conversation_config") or {}).get("agent") or {}).get("prompt", {}).get("tools") or []]
    out.append(Check("lead_capture_tool",
                     PASS if "capture_front_desk_lead" in tools else WARN,
                     f"tools: {', '.join(t for t in tools if t) or 'none'}"))

    # 6. Recent traffic and failures
    mine = [c for c in convs if not agent.get("agent_id") or c.get("agent_id") == agent.get("agent_id")]
    if not mine:
        out.append(Check("recent_calls", UNKNOWN, "no conversations in snapshot"))
    else:
        mine.sort(key=lambda c: c.get("start_time_unix_secs", 0), reverse=True)
        latest = mine[0]
        age_days = int((now - latest.get("start_time_unix_secs", 0)) / DAY)
        failed = [c for c in mine if c.get("status") == "failed"]
        status = FAIL if latest.get("status") == "failed" else (WARN if age_days > 14 else PASS)
        out.append(Check("latest_call", status,
                         f"latest call {age_days}d ago, status={latest.get('status')}"))
        reasons = []
        for c in failed:
            det = _load(d, f"conv_{c['conversation_id']}.json") or {}
            r = ((det.get("metadata") or {}).get("error") or {}).get("reason") or "?"
            reasons.append(r.split("]")[0].lstrip("[") if r.startswith("[") else r[:40])
        summary = ", ".join(f"{r} x{reasons.count(r)}" for r in sorted(set(reasons))) or "none"
        out.append(Check("failed_calls", FAIL if failed else PASS,
                         f"{len(failed)}/{len(mine)} recent calls failed to start ({summary})"))

    # 7. Billing visibility
    out.append(Check("subscription_quota", UNKNOWN,
                     "not readable here; check credits/billing in the ElevenLabs dashboard"))

    # 8. Recording disclosure vs. recording setting
    record = (ps.get("privacy") or {}).get("record_voice")
    first = ((agent.get("conversation_config") or {}).get("agent") or {}).get("first_message") or ""
    disclosed = "record" in first.lower()
    out.append(Check("recording_disclosure",
                     PASS if (not record or disclosed) else FAIL,
                     f"record_voice={record}, disclosed in greeting={disclosed}, "
                     f"retention_days={(ps.get('privacy') or {}).get('retention_days')}"))
    return out


def fetch(d: Path, agent_id: str) -> None:  # pragma: no cover - network
    import os
    import httpx
    d.mkdir(parents=True, exist_ok=True)
    h = {"xi-api-key": os.getenv("ELEVENLABS_API_KEY", "proxy-injected")}
    base = "https://api.elevenlabs.io/v1"
    with httpx.Client(headers=h, timeout=30) as c:
        for name, path in [("agent.json", f"/convai/agents/{agent_id}"),
                           ("settings.json", "/convai/settings"),
                           ("webhooks.json", "/workspace/webhooks"),
                           ("conversations.json",
                            f"/convai/conversations?agent_id={agent_id}&page_size=30")]:
            r = c.get(base + path)
            r.raise_for_status()
            (d / name).write_text(r.text)
        for conv in json.loads((d / "conversations.json").read_text()).get("conversations", []):
            if conv.get("status") == "failed":
                r = c.get(f"{base}/convai/conversations/{conv['conversation_id']}")
                if r.is_success:
                    (d / f"conv_{conv['conversation_id']}.json").write_text(r.text)


def main(argv: list[str]) -> int:
    if argv[:1] == ["--fetch"]:
        fetch(Path(argv[1]), argv[2])
        argv = [argv[1]]
    now = None
    if "--now" in argv:
        i = argv.index("--now")
        now = float(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    checks = evaluate(Path(argv[0]), now)
    for ch in checks:
        print(f"{ch.status:8} {ch.name:22} {ch.detail}")
    return 1 if any(c.status == FAIL for c in checks) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
