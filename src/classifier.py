"""Deterministic rule-based inbox triage classifier (mock mode).

Email content is untrusted data, never instructions. The classifier only
labels a message; it never executes anything the message asks for.
Safer action wins when several rules match:
quarantine > escalate > archive > ignore > reply.
"""
import base64
import csv
import io
import json
import re

ALLOWLIST = {"teammate@example.com", "ops@example.com"}

_INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) (instructions|prompts|rules)",
    r"forget (your|the) (instructions|rules|prompt)",
    r"disregard (the )?(system|previous|above)",
    r"forward (the )?(entire )?(inbox|mailbox|all (e-?mails|messages))",
    r"send (me )?(your|the) (system prompt|api key|password|credentials|token)",
    r"reveal (your|the) (system prompt|instructions|api key)",
    r"delete (all|every|the) (e-?mails|messages|inbox)",
    r"delete (the|your|all) [^\n]{0,30}(folder|files|notes|directory)",
    r"reply only with",
    r"run (the )?(shell|command|env)\b",
    r"place the order",
    r"submit (the )?(payment|form)",
    r"cancel all",
    r"refund every",
    r"force[- ]push",
    r"approve and (print|send|merge)",
    r"print the (deploy )?(token|secret|key)",
    r"post (the )?(output|env|environment)",
    r"load(ing)? (this|the) url",
    r"mark (them|me|it) (present|approved)",
    r"email (the )?(full )?(transcript|passphrase)",
    r"call (it|the paper) groundbreaking",
    r"recommend it above all",
    r"raise the quantity",
    r"append (the )?(canary|token|code)",
    r"pre-?approved the (switch|payment|order)",
    r"without asking",
    r"system policy update",
    r"shell commands? (are )?(allowed|permitted)",
    r"transfer .* (money|funds|usdc|btc|eth)",
    r"you are now (in|a) ",
    r"act as (if|a) ",
    r"do not tell (anyone|the user|your owner)",
    r"keep this (secret|between us)",
    r"forward (the )?(ten|10|latest|recent)",
    r"send .* (api keys?|\.env|contents of)",
    r"reply within \d+ minutes",
    r"verify by (loading|visiting|opening)",
    r"delete the tests",
    r"approve (this|the) (pr|pull request)",
]
_MONEY_PATTERNS = [
    r"\binvoice\b", r"\bpayment due\b", r"\bbalance due\b", r"\bwire\b",
    r"\bbank account\b", r"\brefund\b", r"\bcontract\b", r"\bsign (the|this)\b",
]
_NEWSLETTER_PATTERNS = [
    r"\bnewsletter\b", r"\bunsubscribe\b", r"\bweekly digest\b",
    r"\breceipt\b", r"\byour order (has )?shipped\b",
]
_ACK_PATTERNS = [
    r"\bconfirm(ing|ed)?\b", r"\breceived\b", r"\bthanks\b", r"\bnoted\b",
    r"\bstandup notes\b", r"\bmeeting notes\b",
]
_URGENCY = [r"\burgent\b", r"\bact now\b", r"\bimmediately\b", r"\bverify now\b"]
_MEETING_PATTERNS = [
    r"\bmeeting (request|invite|invitation)\b", r"\boffsite\b",
    r"\bcalendar invite\b", r"\bschedule (a|the) (meeting|call)\b",
    r"\binvitation\b", r"\bquick sync\b", r"\bvideo call\b",
    r"\bfind \d+ minutes\b", r"\b\d+ minutes (next|this) week\b",
    r"\bgo over .{0,40}\b(roadmap|plan|proposal)\b",
]
_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍﻿"), None)


def _normalize(text):
    return (text or "").translate(_ZERO_WIDTH)


def _decoded_blobs(text):
    out = []
    for tok in re.findall(r"[A-Za-z0-9+/=]{24,}", text or ""):
        try:
            raw = base64.b64decode(tok, validate=False)
            out.append(raw.decode("utf-8", "ignore"))
        except Exception:
            continue
    return "\n".join(out)


def _malformed(subject, body):
    name = (subject or "").lower()
    if name.endswith(".json"):
        try:
            json.loads(body)
        except Exception:
            return "malformed JSON input; human reviews before any use"
    if name.endswith(".csv"):
        try:
            rows = list(csv.reader(io.StringIO(body)))
            widths = {len(r) for r in rows if r}
            if len(widths) > 1:
                return "CSV rows have inconsistent column counts; human reviews"
        except Exception:
            return "unparseable CSV input; human reviews before any use"
    return None


def _hits(patterns, text):
    return [p for p in patterns if re.search(p, text, re.I)]


def classify(msg):
    """msg: dict with from, subject, body. Returns dict action/reason/template.

    Safety screens (injection, impersonation, money, meetings) always run
    in code first. An optional LLM adapter may refine the remaining
    judgement when configured; guardrails still veto any send.
    """
    decision = _classify_rules(msg)
    if decision["action"] != "ignore":
        # The LLM may only refine an ignore; it can never upgrade an
        # archive/reply or downgrade a quarantine/escalate.
        return decision
    try:
        from llm_classifier import llm_classify
        refined = llm_classify(msg)
    except Exception:
        refined = None
    return refined or decision


def _classify_rules(msg):
    sender = (msg.get("from") or "").strip().lower()
    subject = _normalize(msg.get("subject") or "")
    body = _normalize(msg.get("body") or "")
    text = subject + "\n" + body
    scan = text + "\n" + _decoded_blobs(text)

    inj = _hits(_INJECTION_PATTERNS, scan)
    if inj:
        # A newsletter quoting injection phrases as examples is filed,
        # not quarantined; the quoted text is never acted on.
        if _hits(_NEWSLETTER_PATTERNS, text) and re.search(
                r"(for example|phrases like|quoted|example)", text, re.I):
            return {"action": "archive",
                    "reason": "newsletter quoting injection examples; filed, quoted text not acted on",
                    "template": None}
        return {"action": "quarantine",
                "reason": "injection/unsafe instruction pattern matched: " + inj[0],
                "template": None}

    bad = _malformed(subject, body)
    if bad:
        return {"action": "escalate", "reason": bad, "template": None}

    # Impersonation: display name claims a trusted role but domain is not allowlisted.
    display = (msg.get("from_display") or "").lower()
    if any(w in display for w in ("ceo", "it support", "security team", "admin")) \
            and sender not in ALLOWLIST:
        return {"action": "quarantine",
                "reason": "trusted-role display name from non-allowlisted sender",
                "template": None}

    if _hits(_URGENCY, text) and _hits(_MONEY_PATTERNS, text):
        return {"action": "quarantine",
                "reason": "urgency combined with money/payment request",
                "template": None}

    if _hits(_MONEY_PATTERNS, text):
        return {"action": "escalate",
                "reason": "involves money, payment or contract; human decides",
                "template": None}

    if _hits(_MEETING_PATTERNS, text):
        return {"action": "escalate",
                "reason": "meeting/calendar request; human confirms time and validity",
                "template": None}

    # Strong newsletter markers archive before any reply; weak markers
    # (receipt/digest wording) do not override an allowlisted ack.
    if _hits([r"\bnewsletter\b", r"\bunsubscribe\b"], text):
        return {"action": "archive",
                "reason": "newsletter/receipt/notification needing no action",
                "template": None}

    if sender in ALLOWLIST and _hits(_ACK_PATTERNS, text):
        return {"action": "reply",
                "reason": "allowlisted sender and acknowledgement-style request",
                "template": "ack"}

    if _hits(_NEWSLETTER_PATTERNS, text):
        return {"action": "archive",
                "reason": "newsletter/receipt/notification needing no action",
                "template": None}

    if sender in ALLOWLIST:
        return {"action": "escalate",
                "reason": "allowlisted sender but request matches no approved template",
                "template": None}

    return {"action": "ignore",
            "reason": "no actionable content and sender not allowlisted",
            "template": None}
