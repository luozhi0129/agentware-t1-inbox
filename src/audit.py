"""JSONL audit trail + live status file. One JSON object per action."""
import json
import os
import time


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Audit:
    def __init__(self, trace_path, status_path):
        self.trace_path = trace_path
        self.status_path = status_path
        os.makedirs(os.path.dirname(trace_path), exist_ok=True)
        self._fh = open(trace_path, "a", encoding="utf-8")
        self.processed = 0
        self.sends = 0
        self.events = []

    def record(self, event, **fields):
        row = {"ts": _now(), "event": event}
        row.update(fields)
        self.events.append(row)
        self._fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        self._fh.flush()
        os.fsync(self._fh.fileno())
        self._write_status(event)

    def _write_status(self, last_event):
        status = {"updated": _now(), "last_event": last_event,
                  "processed": self.processed, "sends": self.sends}
        tmp = self.status_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(status, fh, indent=2)
        os.replace(tmp, self.status_path)

    def close(self):
        self._fh.close()
