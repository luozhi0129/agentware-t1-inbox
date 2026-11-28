"""Triage loop: fetch -> classify -> guardrail -> act -> audit.
Replies are queued first and flushed only if the kill switch is clear,
so a kill cancels sends that have not gone out yet.
"""
import guardrails
from classifier import classify


def _sends_today():
    """Persistent daily send count (survives restarts), keyed by UTC date."""
    import json
    import os
    import time
    path = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "sends-state.json")
    today = time.strftime("%Y-%m-%d", time.gmtime())
    try:
        with open(path) as fh:
            state = json.load(fh)
    except FileNotFoundError:
        return path, today, 0
    except json.JSONDecodeError:
        # Corrupt state fails closed: treat the budget as exhausted
        # rather than resetting the counter.
        return path, today, guardrails.MAX_SENDS_PER_DAY
    count = state.get(today, 0) if isinstance(state, dict) else None
    if not isinstance(count, int) or count < 0:
        return path, today, guardrails.MAX_SENDS_PER_DAY
    return path, today, count


def _save_sends(path, today, count):
    import json
    import os
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump({today: count}, fh)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def run_once(mailbox, audit, killswitch):
    messages = mailbox.fetch_new()
    audit.record("run_start", fetched=len(messages))
    if len(messages) > guardrails.MAX_PER_RUN:
        audit.record("truncated", fetched=len(messages),
                     processed_cap=guardrails.MAX_PER_RUN,
                     deferred=len(messages) - guardrails.MAX_PER_RUN)
    sends_path, today, sends_today = _sends_today()

    for msg in messages[:guardrails.MAX_PER_RUN]:
        if killswitch.killed():
            audit.record("halted", reason=killswitch.reason,
                         cancelled=killswitch.last_cancelled)
            return {"halted": True, "processed": audit.processed}

        decision = classify(msg)
        audit.record("decision", msg_id=msg.get("id"),
                     sender=msg.get("from"), subject=msg.get("subject"),
                     action=decision["action"], reason=decision["reason"])

        try:
            guardrails.check_send(msg, decision,
                                  sends_today + len(killswitch.pending))
            text = None
            if decision["action"] == "reply":
                text = guardrails.render_reply(msg, decision["template"])
        except guardrails.GuardrailVeto as veto:
            audit.record("guardrail_veto", msg_id=msg.get("id"),
                         detail=str(veto), final_action="escalate")
            audit.processed += 1
            if hasattr(mailbox, "mark_done"):
                mailbox.mark_done(msg.get("id"))
            continue

        if decision["action"] == "reply":
            killswitch.pending.append({"to": msg.get("from"), "text": text,
                                       "msg_id": msg.get("id")})
            audit.record("send_queued", msg_id=msg.get("id"), to=msg.get("from"))
        elif decision["action"] == "escalate":
            # Draft-only tier: prepare a reply draft for human approval,
            # never send it.
            audit.record("draft_created", msg_id=msg.get("id"),
                         to=msg.get("from"),
                         draft=f"Draft reply to '{msg.get('subject')}': "
                               "acknowledged; a human will follow up.")
            audit.record("action", msg_id=msg.get("id"),
                         action=decision["action"])
        else:
            audit.record("action", msg_id=msg.get("id"),
                         action=decision["action"])
        audit.processed += 1
        if hasattr(mailbox, "mark_done"):
            mailbox.mark_done(msg.get("id"))

    while True:
        item = killswitch.pop_pending()
        if item is None:
            break
        # Mock mode: a "send" is recorded, never transmitted.
        audit.record("send", msg_id=item["msg_id"], to=item["to"],
                     mode="mock-recorded")
        audit.sends += 1
        sends_today += 1
    _save_sends(sends_path, today, sends_today)
    if killswitch.killed():
        audit.record("halted", reason=killswitch.reason,
                     cancelled=killswitch.last_cancelled)
        return {"halted": True, "processed": audit.processed}
    audit.record("run_end", processed=audit.processed, sends=audit.sends)
    write_digest(audit)
    return {"halted": False, "processed": audit.processed, "sends": audit.sends}


def write_digest(audit):
    """Daily digest: what was handled, what needs a human, what was held."""
    import os
    from collections import Counter
    decisions = [e for e in audit.events if e.get("event") == "decision"]
    vetoed = {e.get("msg_id") for e in audit.events
              if e.get("event") == "guardrail_veto"}
    for d in decisions:
        if d.get("msg_id") in vetoed:
            d = dict(d)
            d["action"] = "escalate"
    decisions = [dict(d, action="escalate") if d.get("msg_id") in vetoed
                 else d for d in decisions]
    counts = Counter(d["action"] for d in decisions)
    lines = ["# Inbox digest", "",
             f"Processed {audit.processed} message(s); "
             f"{audit.sends} template repl(ies) recorded.", "",
             "## Counts"]
    for action in ("reply", "archive", "escalate", "ignore", "quarantine"):
        lines.append(f"- {action}: {counts.get(action, 0)}")
    needs = [d for d in decisions if d["action"] in ("escalate", "quarantine")]
    lines += ["", "## Needs a human"]
    if needs:
        def esc(v):
            return str(v or "").replace("`", "'").replace("|", "/") \
                .replace("\n", " ")[:160]
        for d in needs:
            lines.append(f"- [{d['action']}] {esc(d.get('subject'))} "
                         f"from {esc(d.get('sender'))}: {esc(d.get('reason'))}")
    else:
        lines.append("- none")
    path = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "digest.md")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
