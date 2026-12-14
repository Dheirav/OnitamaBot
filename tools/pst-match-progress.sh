#!/bin/bash
# Read-only progress for a run that fits evaluation tables and plays each against the Java engine.
# Usage: pst-match-progress.sh DIR TOTAL_GAMES
# DIR holds one folder per match (each with games-*.jsonl from tools/vs_java.py) and a file `started`, written when
# the matches begin. The ETA is from the rate measured since then. No scores are shown: a partial score is not a result.
d=${1:?usage: pst-match-progress.sh DIR TOTAL_GAMES}; total=${2:?usage: pst-match-progress.sh DIR TOTAL_GAMES}
fits=$(ls "$d"/fit-*.log 2>/dev/null | wc -l); tables=$(ls "$d"/*.txt 2>/dev/null | wc -l)
# Only a run that fits tables next to its matches has these (docs/pst-run1); for any other the line would say 0 and mislead.
[ "$fits" -gt 0 ] && echo "tables fitted: $tables (fits started: $fits)"
games=$(cat "$d"/*/games-*.jsonl 2>/dev/null | grep -vc '"skipped": true'); games=${games:-0}
matches_done=$(ls "$d"/*/ALL_DONE 2>/dev/null | wc -l)
echo "PROGRESS: $games of about $total games ($matches_done matches finished)"
if [ -f "$d/ALL_DONE" ]; then echo "ALL DONE"
elif [ -f "$d/started" ] && [ "$games" -ge 20 ]; then
  python3 -I -c "
import datetime, os, sys, time
games, total = int(sys.argv[1]), int(sys.argv[2])
rate = (time.time() - os.path.getmtime(sys.argv[3])) / games
eta = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))) + datetime.timedelta(seconds=max(0, total - games) * rate)
print(f'ETA: {eta:%d %b %H:%M} IST (from {rate:.1f} s a game measured since the matches began)')" "$games" "$total" "$d/started"
else echo "ETA: not enough games yet to measure a rate"; fi
exit 0
