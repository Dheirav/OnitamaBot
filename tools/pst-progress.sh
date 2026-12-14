#!/bin/bash
# Read-only progress for `tune games` (rust/src/bin/tune.rs). Usage: pst-progress.sh DIR
# The run rewrites DIR/progress.txt every two seconds. The ETA is from the run's own measured rate of games.
d=${1:?usage: pst-progress.sh DIR}
[ -f "$d/progress.txt" ] || { echo "PROGRESS: not started ($d/progress.txt is missing)"; exit 0; }
python3 -I - "$d/progress.txt" <<'PY'
import datetime, sys
v = {}
for line in open(sys.argv[1], encoding="utf8"):
    w = line.split()
    if len(w) >= 2:
        v[w[0]] = w[1:]
done, total = int(v["games"][0]), int(v["games"][2])
started, updated = int(v["started"][0]), int(v["updated"][0])
print(f"PROGRESS: {done} of {total} games ({int(v['positions'][0]):,} positions, {updated - started} s so far)")
ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
if v["finished"][0] == "1":
    print("ALL DONE")
elif done >= 200 and updated > started:
    rate = done / (updated - started)
    eta = datetime.datetime.fromtimestamp(updated + (total - done) / rate, ist)
    print(f"ETA: {eta:%d %b %H:%M} IST (from {rate:.0f} games a second measured so far)")
else:
    print("ETA: not enough games yet to measure a rate")
age = datetime.datetime.now().timestamp() - updated
if v["finished"][0] != "1" and age > 60:
    print(f"WARNING: no update for {age:.0f} s, the run may have stopped")
PY
exit 0
