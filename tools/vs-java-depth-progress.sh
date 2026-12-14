#!/bin/bash
# Read-only progress for the three equal-depth matches in docs/vs-java-depth (d6, d8, d8v6 one after another, d6q alongside).
d=${1:-/home/dheirav/Code/Onitama/docs/vs-java-depth}
done_n=0
for s in d6 d8 d8v6 d6q; do
  n=$(cat "$d/$s"/games-*.jsonl 2>/dev/null | grep -vc '"skipped": true'); n=${n:-0}
  done_n=$((done_n + n))
  if [ -f "$d/$s/ALL_DONE" ]; then echo "  $s: finished ($n games)"; else echo "  $s: $n of about 200 games"; fi
done
echo "PROGRESS: $done_n of about 800 games"
[ -f "$d/ALL_DONE" ] && echo "ALL DONE"
exit 0
