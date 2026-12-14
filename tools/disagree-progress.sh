#!/bin/bash
# Read-only progress for tools/disagree.py. Usage: disagree-progress.sh DIR
# The ETA comes from the rate measured since the workers started; it is not printed until a few positions are done.
d=${1:?usage: disagree-progress.sh DIR}
total=$(cat "$d/total" 2>/dev/null) || { echo "no such run: $d"; exit 1; }
done_n=$(cat "$d"/results-*.jsonl 2>/dev/null | wc -l)
started=$(cat "$d/started" 2>/dev/null)
now=$(date +%s)
echo "PROGRESS: $done_n of $total positions"
if [ -n "$started" ]; then
  el=$((now - started))
  echo "elapsed: $((el / 60)) min $((el % 60)) s"
  if [ "$done_n" -ge 5 ] && [ "$done_n" -lt "$total" ]; then
    left=$(( (total - done_n) * el / done_n ))
    echo "ETA: $(TZ=Asia/Kolkata date -d "+${left} seconds" '+%d %b %H:%M') IST (from the measured rate, $((left / 60)) min left)"
  fi
fi
[ -f "$d/ALL_DONE" ] && echo "ALL DONE: python3 tools/disagree.py report --dir $d"
exit 0
