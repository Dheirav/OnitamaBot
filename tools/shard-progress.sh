#!/bin/bash
# Read-only progress for a match split over several processes. Usage: shard-progress.sh DIR
# Logs are DIR/<stage>-<n>.log, each written by tools/match_eval.py, which prints "[done/total, Ns left]" from its own
# measured rate. The processes run side by side, so a stage ends when its slowest one does.
d=${1:?usage: shard-progress.sh DIR}
for stage in $(ls "$d"/*-[0-9].log 2>/dev/null | sed 's/.*\///; s/-[0-9]*\.log//' | sort -u); do
  done_n=0; total=0; left=0; fin=0; n=0
  for f in "$d"/$stage-*.log; do
    n=$((n+1))
    if grep -q "openings (.* skipped" "$f"; then fin=$((fin+1)); l=$(grep -E "^opening" "$f" | tail -1); fi
    last=$(grep -E "^opening" "$f" | tail -1)
    a=$(echo "$last" | sed -n 's/.*\[\([0-9]*\)\/\([0-9]*\),.*/\1/p'); b=$(echo "$last" | sed -n 's/.*\[\([0-9]*\)\/\([0-9]*\),.*/\2/p')
    s=$(echo "$last" | sed -n 's/.*, \([0-9]*\)s left.*/\1/p')
    done_n=$((done_n + ${a:-0})); total=$((total + ${b:-0})); [ "${s:-0}" -gt "$left" ] && left=${s:-0}
  done
  if [ "$fin" -eq "$n" ]; then echo "PROGRESS: $stage finished ($n of $n processes)"; else
    echo "PROGRESS: $stage $done_n of $total openings, $fin of $n processes finished"
    [ "$done_n" -gt 0 ] && echo "ETA for $stage: $(TZ=Asia/Kolkata date -d "+${left} seconds" '+%d %b %H:%M') IST (the slowest process's own measured rate)"
  fi
done
[ -f "$d/ALL_DONE" ] && echo "ALL DONE: python3 tools/sum_matches.py $d/m1M-*.log ; python3 tools/sum_matches.py $d/m12M-*.log"
exit 0
