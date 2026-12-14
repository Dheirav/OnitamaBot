#!/bin/bash
# Read-only progress for a set of tools/ponder_probe.py runs. Usage: ponder-probe-progress.sh DIR
# Each run writes NAME.progress as "done todo seconds [finished]". The ETA is from the slowest run's own rate.
D=${1:?usage: ponder-probe-progress.sh DIR}
python3 -I - "$D" <<'PY'
import sys, time, glob, os
from datetime import datetime, timedelta, timezone
rows = []
for p in sorted(glob.glob(os.path.join(sys.argv[1], "*.progress"))):
    w = open(p).read().split()
    if len(w) >= 3:
        rows.append((os.path.basename(p)[:-9], int(w[0]), int(w[1]), float(w[2]), len(w) > 3))
if not rows:
    print("PROGRESS: 0 runs have started"); sys.exit()
done, todo = sum(r[1] for r in rows), sum(r[2] for r in rows)
fin = sum(r[4] for r in rows)
print(f"PROGRESS: {done} of {todo} searches ({fin} of {len(rows)} runs finished)")
for name, d, t, secs, f in rows:
    print(f"  {name:<16} {d:>3} of {t}  {'finished' if f else 'running'} ({secs / 60:.0f} min)")
left = [secs * (t - d) / d for _, d, t, secs, f in rows if not f and d >= 5]
if fin == len(rows):
    print("ALL DONE")
elif left and len(left) == len(rows) - fin:
    ist = timezone(timedelta(hours=5, minutes=30))
    print("ETA:", (datetime.now(ist) + timedelta(seconds=max(left))).strftime("%d %b %H:%M IST"), "(from the slowest run's own rate; later moves can cost more or less)")
else:
    print("  ETA: not enough searches yet to measure a rate")
PY
