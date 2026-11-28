"""Entry point.

  python3 src/main.py --mode mock --once
  python3 src/main.py --mode mock --watch 600 --kill-port 8765

Mock mode needs no keys and makes no network calls except the optional
localhost kill endpoint. Kill layers: STOP file, SIGINT/SIGTERM, POST /kill.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent import run_once
from audit import Audit
from killswitch import KillSwitch
from mailbox import LiveMailbox, MockMailbox

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["mock", "live"], default="mock")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--watch", type=int, default=0, help="seconds between runs")
    ap.add_argument("--kill-port", type=int, default=0)
    ap.add_argument("--fixture", default=os.path.join(ROOT, "fixtures", "mock_inbox.json"))
    args = ap.parse_args()
    if args.watch < 0:
        ap.error("--watch must be >= 0")

    mailbox = MockMailbox(args.fixture) if args.mode == "mock" else LiveMailbox()
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    audit = Audit(os.path.join(ROOT, "traces", f"run-{stamp}.jsonl"),
                  os.path.join(ROOT, "status.json"))
    switch = KillSwitch()
    switch.install_signal_handlers()
    if args.kill_port:
        switch.start_http(args.kill_port)
        print(f"kill endpoint: POST http://127.0.0.1:{args.kill_port}/kill", flush=True)
    print("watching inbox (mock): budget 20/run, 5 sends/day", flush=True)

    try:
        while True:
            result = run_once(mailbox, audit, switch)
            print(f"run result: {result}", flush=True)
            if args.once or result["halted"] or not args.watch:
                break
            for _ in range(args.watch):
                if switch.killed():
                    break
                time.sleep(1)
            if switch.killed():
                audit.record("halted", reason=switch.reason)
                break
    finally:
        audit.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
