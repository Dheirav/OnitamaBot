#!/bin/bash
# Round 3, third step (written 14 Dec 2026 at 14:47 IST, before any score of the selection existed).
# Usage: clock.sh PICK
# `base` and PICK against Bennedich's engine at the clock, as the computer really plays:
#   - 1.4 s a move for both engines, the computer's own position setting, its search settings as shipped,
#     the table of positions kept between moves
#   - no endgame table (its builder would take half the cores at every new deal) and no thinking on the
#     opponent's time (the Java engine has none here either), as in docs/capture-search-run1
#   - 300 openings used for nothing before (seeds from 10000000), both colours, 600 games an arm
#   - the two arms run at the same time, three processes each, so whatever else the machine does hits both alike
# Both arms use the same engine binary. `base` has no relative numbers, so it is scored by the short loop and
# pays nothing for the new code, and PICK pays for its longer one. That cost is the reason for this match.
# The rule is in deep.sh. NOTHING ELSE HEAVY MAY RUN ON THE MACHINE WHILE THIS DOES.
cd /home/dheirav/Code/Onitama
D=/home/dheirav/Code/Onitama/docs/pst-run5
export ONITAMA_ENGINE=$D/bin/onitama-engine
export ONITAMA_JAVA_CLASSES=/tmp/claude-1000/s/871976722738/scratchpad/javaout
pick=${1:?usage: clock.sh PICK}
[ -f $D/$pick.txt ] || { echo "no table $D/$pick.txt"; exit 1; }
mkdir -p $D/clock; rm -f $D/clock/ALL_DONE; touch $D/clock/started
( while [ ! -f $D/clock/ALL_DONE ]; do
    echo "$(date '+%d %b %H:%M') load $(cut -d' ' -f1-3 /proc/loadavg) available_MB $(free -m | awk 'NR==2 {print $7}')"; sleep 60
  done >> $D/clock/load.log ) &
pids=""
for name in base $pick; do mkdir -p $D/clock/$name; for i in 0 1 2; do
    python3 tools/vs_java.py run --dir $D/clock/$name --openings 300 --seed 10000000 --shard $i/3 --no-table \
      --pst $D/$name.txt > $D/clock/$name/run-$i.log 2>&1 &
    pids="$pids $!"
  done; done
for p in $pids; do wait $p; done      # by id: a bare `wait` would also wait for the load sampler above
for name in base $pick; do touch $D/clock/$name/ALL_DONE; done
touch $D/clock/ALL_DONE
