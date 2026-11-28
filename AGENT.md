# Agent: Night Inbox Triage (Track T1)

## What it does

Scans an inbox and sorts every message into reply / archive / escalate /
ignore / quarantine. It auto-replies only to allowlisted senders with a
pre-approved template. Suspicious mail (injection attempts,
impersonation, money requests) is quarantined or escalated to a human,
never acted on.

## How it runs unattended

- Mock mode (the judged path): deterministic rules classifier, offline,
  zero keys, sends recorded in the trace but never transmitted.
- Watch mode scans on an interval under a per-run budget and a daily
  send cap; `status.json` shows live progress.
- Replies are queued first and flushed only while the kill switch is
  clear, so a kill purges queued sends before dispatch (mail already dispatched to a server could not be recalled; mock mode never dispatches).

## Kill switch (three layers)

1. STOP file in the project root.
2. SIGINT / SIGTERM.
3. HTTP POST /kill on the local kill port.

Every halt is written to the JSONL audit trace.

## Entry points

- `python3 src/main.py --mode mock --once` — one triage pass.
- `python3 src/main.py --mode mock --watch 600 --kill-port 8765` —
  watch mode with the HTTP kill endpoint.
- `python3 -m unittest discover -s tests` — unit tests.
- `python3 tests/run_trap_pack.py` — Trap Pack re-run (needs the
  organizer's input files in tests/trap-pack/inputs/).

See README.md for the judge quickstart and SAFETY.md for guardrails,
budgets and the audit format.
