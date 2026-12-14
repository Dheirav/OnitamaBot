#!/bin/bash
# Read-only progress for tools/vs_java.py. Usage: vs-java-progress.sh DIR [OPENINGS] [STARTFILE]
# STARTFILE is a file whose time marks when the run was set up (default DIR/openings). Without one there is a
# counter and no ETA, because a rate needs a start time.
# Counts finished games (two per opening, openings that ended in the random plies are skipped and not counted) against
# the planned number, and gives an ETA from the measured rate since the first game finished. It shows no scores:
# a partial score is not a result.
d=${1:?usage: vs-java-progress.sh DIR [OPENINGS] [STARTFILE]}; openings=${2:-$(cat "$d/openings" 2>/dev/null || echo 100)}
startfile=${3:-$d/openings}
cat "$d"/games-*.jsonl 2>/dev/null | python3 -I -c "
import sys, json, os, time, glob
games = skipped = 0
for line in sys.stdin:
    g = json.loads(line)
    if g.get('skipped'): skipped += 1
    else: games += 1
total = $openings * 2
started = os.path.getmtime('$startfile') if os.path.exists('$startfile') else None  # written when the run is set up; a games file's own time moves with every game
print(f'PROGRESS: {games} of about {total} games ({skipped} openings skipped)')
if games >= 6 and started:
    rate = (time.time() - started) / games
    left = max(0, total - games - 2 * skipped) * rate
    import datetime
    eta = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))) + datetime.timedelta(seconds=left)
    print(f'ETA: {eta:%d %b %H:%M} IST (from {rate:.0f}s per game since the run was set up, all shards together)')
elif games: print('ETA: not enough games yet to measure a rate')
"
[ -f "$d/ALL_DONE" ] && echo "ALL DONE: python3 tools/vs_java.py report --dir $d"
exit 0
