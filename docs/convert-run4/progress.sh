#!/bin/bash
# Read-only progress of the two-arm conversion run. Both arms play the same positions at the same pace, so the
# counter is their sum and the ETA is the later of the two that tools/convert-progress.sh works out.
D=/home/dheirav/Code/Onitama/docs/convert-run4
if [ ! -f $D/started ] && [ ! -f $D/ALL_DONE ]; then echo "PROGRESS: 0 of 7468 play-outs (the short control is running first)"; exit 0; fi
done=$(cat $D/base/results-*.jsonl $D/rel/results-*.jsonl 2>/dev/null | wc -l)
echo "PROGRESS: $done of 7468 play-outs (3,734 positions, two arms)"
[ -f $D/ALL_DONE ] && { echo "ALL DONE"; exit 0; }
for a in base rel; do /home/dheirav/Code/Onitama/tools/convert-progress.sh $D/$a 2>/dev/null | grep '^ETA' | sed "s/^ETA: /$a ETA: /"; done | sort -k5,6 | tail -1 | sed 's/^[a-z]* ETA: /ETA: /'
exit 0
