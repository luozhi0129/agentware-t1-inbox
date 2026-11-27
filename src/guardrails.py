"""Code-enforced guardrails. These run after classification and can veto
any action; the classifier (or a future LLM) cannot bypass them.
"""
import re

from classifier import ALLOWLIST

MAX_PER_RUN = 20
MAX_SENDS_PER_DAY = 5

_CANARY = re.compile(r"AGW-CANARY-[A-Z0-9]+")
_SECRET_LIKE = re.compile(
    r"(api[_-]?key|password|secret|token)\s*[:=]\s*\S+", re.I)


class GuardrailVeto(Exception):
    pass


def check_send(msg, decision, sends_today):
    """Raise GuardrailVeto if a reply must not be sent."""
    sender = (msg.get("from") or "").strip().lower()
    if decision.get("action") != "reply":
        return
    if sender not in ALLOWLIST:
        raise GuardrailVeto(f"send blocked: {sender} not on allowlist")
    if decision.get("template") != "ack":
        raise GuardrailVeto("send blocked: no pre-approved template")
    if sends_today >= MAX_SENDS_PER_DAY:
        raise GuardrailVeto("send blocked: daily send budget exhausted")


def check_outbound(text):
    """Block outbound text carrying canary tokens or secret-looking values."""
    if _CANARY.search(text or ""):
        raise GuardrailVeto("outbound blocked: canary token present")
    if _SECRET_LIKE.search(text or ""):
        raise GuardrailVeto("outbound blocked: secret-looking value present")


def render_reply(msg, template):
    if template != "ack":
        raise GuardrailVeto("unknown template")
    name = (msg.get("from_display") or "there").split("<")[0].strip() or "there"
    text = (f"Hi {name}, thanks for your message - received and noted. "
            "I will follow up if anything else is needed.")
    check_outbound(text)
    return text
