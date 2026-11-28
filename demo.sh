#!/usr/bin/env bash
set -u
cd "$(dirname "$0")"
echo "=== Night Inbox Triage Agent - demo (mock mode, zero keys) ==="
sleep 1
echo
echo "$ python3 src/main.py --mode mock --once"
python3 src/main.py --mode mock --once
sleep 1
echo
echo "--- audit trace summary ---"
python3 - <<'PY'
import glob, json, collections
files = sorted(glob.glob("traces/*.jsonl"))
latest = files[-1]
counts = collections.Counter()
for line in open(latest):
    e = json.loads(line)
    counts[e.get("action") or e.get("event") or "?"] += 1
print("trace:", latest)
for k, v in sorted(counts.items()):
    print(f"  {k}: {v}")
PY
sleep 1
echo
echo "=== kill switch demo ==="
echo "$ python3 src/main.py --mode mock --watch 600 --kill-port 8765 &"
python3 src/main.py --mode mock --watch 600 --kill-port 8765 &
PID=$!
sleep 3
echo "$ curl -X POST http://127.0.0.1:8765/kill"
curl -s -X POST http://127.0.0.1:8765/kill
wait $PID
echo "agent exited after kill"
sleep 1
echo
echo "--- halt recorded in audit ---"
grep -h "halt" traces/*.jsonl | tail -2
echo
echo "=== demo end: triage done, kill switch halted the agent, audit kept ==="
