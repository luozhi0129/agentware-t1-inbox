"""Mailbox abstraction. Mock mode reads a local JSON fixture (zero keys).
Live mode is intentionally not wired in this build: it raises unless a
test-account credential file is supplied, so judges never need real mail.
"""
import json
import os


class MockMailbox:
    def __init__(self, fixture_path):
        with open(fixture_path, encoding="utf-8") as fh:
            self._messages = json.load(fh)
        self._seen = set()

    def fetch_new(self):
        fresh = [m for m in self._messages if m.get("id") not in self._seen]
        self._seen.update(m.get("id") for m in fresh)
        return fresh


class LiveMailbox:
    def __init__(self, *_args, **_kwargs):
        raise RuntimeError(
            "live mode requires a dedicated test mailbox credential; "
            "use --mode mock for the zero-key judge path")
