#!/bin/bash
# Read-only progress for tools/convert_test.py. Usage: convert-progress.sh DIR
# DIR/positions.jsonl says how many positions there are, DIR/results-*.jsonl how many are played out. Before the
# positions exist the run is building tables and drawing positions, and DIR/make.log says how far that is.
# No results are shown: a partial result is not a result.
#
# The ETA has two forms, because the two runs so far were laid out differently:
#   * one process a deal, all at once (docs/convert-run1): each deal has its own speed, since slow cards make long
#     wins, so the ETA is worked out for each deal from its own rate and the latest one is shown.
#   * one deal after the other with several workers (docs/convert-run2, DIR/workers holds a number above 1): a
#     position costs about as much as others in its band of distance, so the time left is the measured mean for its
#     band (of its own deal when that deal has played a few) summed over the positions left, over the workers.
#
# A counter alone does not show a run that has stopped: the first start of docs/convert-run2 sat idle for three
# hours behind "drawing the positions". So an unfinished run that has written nothing for 20 minutes gets a
# warning. The longest quiet stretch of a healthy run is a table build, about 10 minutes on a busy machine.
# load.log does not count, because the sampler writes it every minute whether or not anything else runs.
d=${1:?usage: convert-progress.sh DIR}
stale() {
  [ -f "$d/ALL_DONE" ] && return
  python3 -I - "$d" <<'PY'
import os, sys, time
newest = 0
for root, dirs, files in os.walk(sys.argv[1]):
    dirs[:] = [x for x in dirs if x != "trial"]
    for f in files:
        if f != "load.log":
            newest = max(newest, os.path.getmtime(os.path.join(root, f)))
quiet = (time.time() - newest) / 60
if newest and quiet > 20:
    print(f"WARNING: nothing written for {quiet:.0f} minutes, the run may be stuck")
PY
}
if [ ! -f "$d/positions.jsonl" ]; then
  grep "^PROGRESS:" "$d/make.log" 2>/dev/null | tail -1
  echo "stage: $(grep -v '^PROGRESS:' "$d/make.log" 2>/dev/null | tail -1)"
  [ -f "$d/ALL_DONE" ] && echo "STOPPED before the positions were made, see $d/make.log"
  stale
  exit 0
fi
python3 -I - "$d" <<'PY'
import datetime, glob, json, os, sys, time
d = sys.argv[1]
positions = [json.loads(line) for line in open(f"{d}/positions.jsonl")]
total = {}
for p in positions:
    total[p["deal"]] = total.get(p["deal"], 0) + 1
def read(folder):
    return [json.loads(line) for f in glob.glob(f"{folder}/results-*.jsonl") for line in open(f)]
rows = read(d)
done = {}
for r in rows:
    done[r["deal"]] = done.get(r["deal"], 0) + 1
n, of = len(rows), len(positions)
print(f"PROGRESS: {n} of {of} positions played out")
finished = os.path.exists(f"{d}/ALL_DONE")
if os.path.isdir(f"{d}/control") and not finished and not os.path.exists(f"{d}/control/ALL_DONE"):
    # The control: some of the same positions with the referee's table given to the engine, which must win them all.
    print(f"  control (the engine with the referee's table): {len(read(d + '/control'))} played")
for deal in sorted(total):
    print(f"  {deal:<34} {done.get(deal, 0):>4} of {total[deal]}")
if finished:
    print("ALL DONE"); sys.exit(0)
ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
try:
    workers = int(open(f"{d}/workers").read())
except (OSError, ValueError):
    workers = 1
if workers > 1:
    if n < 20:
        print("no rate measured yet (it takes 20 positions)"); sys.exit(0)
    cost = lambda r: r.get("wall", r["seconds"])
    by_deal_band, by_band = {}, {}
    for r in rows:
        by_deal_band.setdefault((r["deal"], r["band"]), []).append(cost(r))
        by_band.setdefault(r["band"], []).append(cost(r))
    overall = sum(cost(r) for r in rows) / n
    mean = lambda xs: sum(xs) / len(xs)
    played = {r["id"] for r in rows}
    left = 0.0
    for p in positions:
        if p["id"] in played:
            continue
        own, band = by_deal_band.get((p["deal"], p["band"]), []), by_band.get(p["band"], [])
        left += mean(own) if len(own) >= 3 else mean(band) if len(band) >= 3 else overall
    when = time.time() + left / workers
    print(f"ETA: {datetime.datetime.fromtimestamp(when, ist):%d %b %H:%M} IST (from the measured time a position takes in "
          f"each band of distance, {workers} at a time; a short control runs before each deal and is not counted)")
    sys.exit(0)
started = f"{d}/started"
if not os.path.exists(started) or n == 0:
    print("no rate measured yet"); sys.exit(0)
etas, unknown = [], False
for deal in total:
    k = done.get(deal, 0)
    if k >= total[deal]:
        continue
    if k < 20:
        unknown = True; continue
    rate = (time.time() - os.path.getmtime(started)) / k
    etas.append((time.time() + (total[deal] - k) * rate, rate, deal))
if unknown or not etas:
    print("ETA: not enough positions played yet to measure a rate for every deal" if unknown else "finishing")
else:
    when, rate, deal = max(etas)
    print(f"ETA: {datetime.datetime.fromtimestamp(when, ist):%d %b %H:%M} IST (the slowest deal, {rate:.1f} s a position measured since the start)")
PY
stale
exit 0
