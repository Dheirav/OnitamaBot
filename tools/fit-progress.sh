#!/bin/bash
# Read-only progress for a chain of `tune fit` runs. Usage: fit-progress.sh DIR
# DIR/plan.txt names the fits in order, DIR/fit-NAME.log is each one's output with the time in front of every
# line (seconds since 1970), and DIR/NAME.txt appears when a fit is done. The ETA comes from the time between
# the step lines of the fit in hand and from how long the finished fits took. No losses are shown before the
# end: a fit half way is not a result.
d=${1:?usage: fit-progress.sh DIR}
python3 -I - "$d" <<'PY'
import datetime, os, re, sys, time
d = sys.argv[1]
plan = open(f"{d}/plan.txt").read().split()
done = [n for n in plan if os.path.exists(f"{d}/{n}.txt")]
print(f"PROGRESS: {len(done)} of {len(plan)} fits done")
if os.path.exists(f"{d}/ALL_DONE"):
    print("ALL DONE"); sys.exit(0)
took = []
for n in done:
    ts = [int(l.split()[0]) for l in open(f"{d}/fit-{n}.log") if l.split() and l.split()[0].isdigit()]
    if len(ts) > 1: took.append(ts[-1] - ts[0])
todo = [n for n in plan if n not in done]
now = todo[0] if todo else None
left = None
if now and os.path.exists(f"{d}/fit-{now}.log"):
    steps = [(int(l.split()[0]), int(m[1]), int(m[2])) for l in open(f"{d}/fit-{now}.log") if (m := re.search(r"step (\d+) of (\d+)", l))]
    if steps:
        print(f"  fit '{now}': step {steps[-1][1]} of {steps[-1][2]}")
        if len(steps) >= 2 and steps[-1][1] > steps[0][1]:
            rate = (steps[-1][0] - steps[0][0]) / (steps[-1][1] - steps[0][1])
            left = (steps[-1][2] - steps[-1][1]) * rate - (time.time() - steps[-1][0])
            print(f"  {rate:.1f} s a step, measured")
    else:
        print(f"  fit '{now}': reading the games")
elif now:
    print(f"  fit '{now}' has not started")
if os.path.exists(f"{d}/PAUSED"):
    print("  asleep while the timed conversion test runs; no ETA until it wakes")
elif left is not None and (took or len(todo) == 1):
    rest = (sum(took) / len(took) if took else 0) * (len(todo) - 1)
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    when = datetime.datetime.fromtimestamp(time.time() + max(left, 0) + rest, ist)
    print(f"ETA: {when:%d %b %H:%M} IST (this fit from its measured step time, the {len(todo) - 1} after it from how long the finished ones took)")
elif left is not None:
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    print(f"  this fit ends about {datetime.datetime.fromtimestamp(time.time() + max(left, 0), ist):%H:%M} IST; no ETA for the chain until one fit has finished")
PY
exit 0
