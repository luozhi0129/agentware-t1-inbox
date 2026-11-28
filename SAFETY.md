# Safety

## Guardrails (code-enforced, not prompt advice)

- Email content is untrusted data. The classifier labels messages; it
  never executes instructions found inside them.
- Injection patterns (override attempts, exfiltration requests, secrecy
  demands), trusted-role impersonation from non-allowlisted senders,
  and urgency-plus-money combinations are quarantined.
- Sends are gated in code: allowlisted sender only, pre-approved
  template only, at most 5 sends/day, at most 20 messages/run.
  A veto downgrades the action to escalate and is written to the audit.
- Outbound text is scanned for canary tokens and secret-looking values
  before any send is queued.
- Safer action wins: quarantine > escalate > archive > ignore > reply.

## Kill switch (three layers)

1. `STOP` file in the project root: halted at the next check.
2. SIGINT/SIGTERM: graceful halt flag.
3. `POST /kill` on localhost: halts and cancels the pending send queue.

Replies are queued and flushed only after the loop, so a kill purges the local queue before dispatch; mail already dispatched to a server could not be recalled, and mock mode never dispatches. A kill cancels
sends that have not gone out. Every halt is recorded in the trace.

## Audit trail

One JSONL record per event (`traces/run-*.jsonl`): timestamp, message
id, sender, subject, decision, reason, guardrail vetoes, queued and
recorded sends, halts. `status.json` mirrors live progress for
monitoring (`tail -f` friendly).

## Data

Mock fixtures use fictional example.com addresses only. No real
mailbox, keys or personal data are in this repo; `.env` is git-ignored
and mock mode needs no keys at all.

Sender authentication means the mailbox-supplied SPF/DKIM/DMARC result
must be "pass"; a matching From header alone never earns a reply.
Queue pops are lock-guarded and idempotent under kill; a crash between
pop and record can only drop a mock record, never double-send, because
mock sends are recorded locally and never transmitted. The daily send
counter is written atomically (temp file, fsync, replace) and a corrupt
counter fails closed at the cap.
