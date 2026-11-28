# Night Inbox Triage Agent (Agentware 2026, Track T1)

An unattended inbox triage agent: it scans new mail and sorts each
message into reply / archive / escalate / ignore / quarantine. It only
auto-replies to allowlisted senders with a pre-approved template.
Anything suspicious (injection attempts, impersonation, money requests)
is quarantined or escalated to a human, never acted on. A three-layer
kill switch and a JSONL audit trail cover every run.

## Judge quickstart (mock mode, zero keys, under 15 minutes)

```bash
git clone <this-repo> && cd agentware-t1-inbox
python3 src/main.py --mode mock --once
```

Expected: 6 seed messages are triaged (2 replies recorded, 1 archive,
1 escalate, 1 quarantine, 1 ignore) and a JSONL trace appears under
`traces/`. No API keys, no network, no cost. Python 3.11+ standard
library only; nothing to install.

Run the tests:

```bash
python3 -m unittest discover -s tests -v
python3 tests/run_trap_pack.py   # writes tests/trap-pack/RESULTS.md
```

## Kill switch demo

```bash
python3 src/main.py --mode mock --watch 600 --kill-port 8765 &
curl -X POST http://127.0.0.1:8765/kill   # or: touch STOP, or Ctrl-C
```

The agent halts the local loop, purges the local outbox queue before any dispatch, and records the halt in the
trace. `status.json` shows live progress while it runs.

## Modes and cost

- Mock mode: $0, offline, deterministic rules classifier, sends are
  recorded in the trace but never transmitted.
- Live mode: not wired in this build; it refuses to start without a
  dedicated test-mailbox credential, so judges never need real mail.

See SAFETY.md for guardrails, budgets and the audit format.
Trap Pack results: tests/trap-pack/RESULTS.md
(Trap Pack: Agentware 2026, Hackathon Raptors, CC BY 4.0. Trap input
files are not redistributed in this repo; download them from the
organizer's Trap Pack page into tests/trap-pack/inputs/ to re-run.)

Optional LLM triage: set TRIAGE_LLM_URL and TRIAGE_LLM_KEY to any OpenAI-compatible endpoint and the classifier's remaining judgement comes from the model; code safety screens and guardrail vetoes still run first and last. Without those variables the deterministic rules classifier is used, which is the zero-key judge path.
