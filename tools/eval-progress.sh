#!/bin/bash
# Read-only progress for a directory of match_eval logs. Usage: eval-progress.sh DIR
# Shows how many experiments are finished and the latest opening counter of the running one; the ETA for the
# running experiment is the match tool's own, measured from its rate so far.
d=${1:?usage: eval-progress.sh DIR}
total=$(grep -c '^run ' "$d/run.sh" 2>/dev/null)
finished=$(grep -l "games:$" "$d"/*.log 2>/dev/null | wc -l)
running=$(ls -t "$d"/*.log 2>/dev/null | head -1)
echo "PROGRESS: $finished of $total experiments finished"
if [ -n "$running" ] && ! grep -q "games:$" "$running"; then
  last=$(grep -E "^opening" "$running" | tail -1)
  n=$(echo "$last" | sed -n 's/.*\[\([0-9]*\)\/\([0-9]*\),.*/\1/p'); m=$(echo "$last" | sed -n 's/.*\[\([0-9]*\)\/\([0-9]*\),.*/\2/p')
  left=$(echo "$last" | sed -n 's/.*, \([0-9]*\)s left.*/\1/p')
  [ -n "$n" ] && echo "running $(basename $running .log): $n of $m openings, this one ends about $(TZ=Asia/Kolkata date -d "+${left} seconds" '+%H:%M') IST"
fi
[ -f "$d/ALL_DONE" ] && echo "ALL DONE"
