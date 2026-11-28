#!/usr/bin/env bash
set -u
cd "$(dirname "$0")"
echo "=== Night Inbox Triage Agent: unattended run + live kill switch ==="
sleep 6
echo "$ python3 src/main.py --mode mock --watch 600 --kill-port 8765 &"
python3 src/main.py --mode mock --watch 600 --kill-port 8765 &
PID=$!
sleep 12
echo
echo "--- live status (status.json) ---"
cat status.json
sleep 10
echo
echo "--- daily digest (digest.md) ---"
cat digest.md
sleep 10
echo
echo "$ curl -X POST http://127.0.0.1:8765/kill"
curl -s -X POST http://127.0.0.1:8765/kill
wait $PID
echo "agent process exited after kill"
sleep 6
echo
echo "--- audit: halt recorded ---"
grep -h '"halted"' traces/run-*.jsonl | tail -1
echo
echo "=== end: triaged unattended, digest written, kill switch halted it ==="
