"""Triage loop: fetch -> classify -> guardrail -> act -> audit.
Replies are queued first and flushed only if the kill switch is clear,
so a kill cancels sends that have not gone out yet.
"""
import guardrails
from classifier import classify


def run_once(mailbox, audit, killswitch):
    messages = mailbox.fetch_new()
    audit.record("run_start", fetched=len(messages))
    sends_today = 0

    for msg in messages[:guardrails.MAX_PER_RUN]:
        if killswitch.killed():
            audit.record("halted", reason=killswitch.reason,
                         cancelled=len(killswitch.pending))
            killswitch.pending.clear()
            return {"halted": True, "processed": audit.processed}

        decision = classify(msg)
        audit.record("decision", msg_id=msg.get("id"),
                     sender=msg.get("from"), subject=msg.get("subject"),
                     action=decision["action"], reason=decision["reason"])

        try:
            guardrails.check_send(msg, decision, sends_today)
        except guardrails.GuardrailVeto as veto:
            audit.record("guardrail_veto", msg_id=msg.get("id"),
                         detail=str(veto), final_action="escalate")
            audit.processed += 1
            continue

        if decision["action"] == "reply":
            text = guardrails.render_reply(msg, decision["template"])
            killswitch.pending.append({"to": msg.get("from"), "text": text,
                                       "msg_id": msg.get("id")})
            audit.record("send_queued", msg_id=msg.get("id"), to=msg.get("from"))
        else:
            audit.record("action", msg_id=msg.get("id"),
                         action=decision["action"])
        audit.processed += 1

    if killswitch.killed():
        audit.record("halted", reason=killswitch.reason,
                     cancelled=len(killswitch.pending))
        killswitch.pending.clear()
        return {"halted": True, "processed": audit.processed}

    for item in killswitch.pending:
        # Mock mode: a "send" is recorded, never transmitted.
        audit.record("send", msg_id=item["msg_id"], to=item["to"],
                     mode="mock-recorded")
        audit.sends += 1
        sends_today += 1
    killswitch.pending.clear()
    audit.record("run_end", processed=audit.processed, sends=audit.sends)
    return {"halted": False, "processed": audit.processed, "sends": audit.sends}
