#!/bin/bash
# Read-only progress for tools/compare.py. Usage: compare-progress.sh DIR
# Counts finished matches (each candidate plays a calibration match and a full match); the ETA is from the rate so far
# and is not printed until two have finished.
d=${1:?usage: compare-progress.sh DIR}
[ -f "$d/progress.json" ] || { echo "no such run: $d"; exit 1; }
python3 -I - "$d" <<'PY'
import json, sys, time
from datetime import datetime, timedelta, timezone
p = json.load(open(sys.argv[1] + "/progress.json"))
print(f"PROGRESS: {p['done']} of {p['total']} matches")
done = len(p["results"])
print(f"{done} of {p['total'] // 2} candidates finished")
el = time.time() - p["started"]
if 2 <= p["done"] < p["total"]:
    left = (p["total"] - p["done"]) * el / p["done"]
    ist = datetime.now(timezone(timedelta(hours=5, minutes=30))) + timedelta(seconds=left)
    print(f"ETA: {ist:%d %b %H:%M} IST (from the measured rate, rough: the calibration matches are much shorter than the full ones)")
if p["done"] == p["total"]:
    print("ALL DONE")
PY
