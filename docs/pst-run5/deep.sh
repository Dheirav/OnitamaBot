#!/bin/bash
# Round 3, second step (written 14 Dec 2026 at 14:47 IST, before any score of the selection existed).
# Usage: deep.sh PICK      PICK is the table that came out ahead of `base` in select/.
# `base` and PICK play Bennedich's engine with both held to depth 10, on 500 openings used for nothing before
# (seeds from 9000000), both colours, about 1,000 games each. This asks two things the selection could not:
# whether the gain is still there on openings the table was not chosen on, and whether it is still there when
# the search is deeper (the card features of 10 Dec lost theirs with depth).
#
# THE RULE FOR ROUND 3, fixed before any match score existed:
#   1. select/: PICK is the arm with the highest score among those with relative numbers. If none is above
#      `base`, the round ends there and the built-in table stays.
#   2. deep/ (this script): if PICK is not above `base` here, the round ends and the built-in table stays.
#   3. clock/ (clock.sh): the built-in table changes to PICK only if PICK scores above `base` at the 1.4 s clock
#      AND the sign test over the pairs of deep/ and clock/ together, the two sets PICK was not chosen on,
#      gives a chance below 0.05. Equal depth cannot decide this alone, because the relative numbers make a
#      position cost more to score and only the clock charges for that.
# Nothing here is timed, so the two arms play at once.
cd /home/dheirav/Code/Onitama
D=/home/dheirav/Code/Onitama/docs/pst-run5
export ONITAMA_ENGINE=$D/bin/onitama-engine
export ONITAMA_JAVA_CLASSES=/tmp/claude-1000/s/871976722738/scratchpad/javaout
pick=${1:?usage: deep.sh PICK}
[ -f $D/$pick.txt ] || { echo "no table $D/$pick.txt"; exit 1; }
mkdir -p $D/deep; rm -f $D/deep/ALL_DONE; touch $D/deep/started
pids=""
for name in base $pick; do mkdir -p $D/deep/$name; for i in 0 1 2 3; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/deep/$name --openings 500 --seed 9000000 --shard $i/4 --depth 10 \
      --weights "qs=9 evade=2 tt=1" --pst $D/$name.txt > $D/deep/$name/run-$i.log 2>&1 &
    pids="$pids $!"
  done; done
for p in $pids; do wait $p; done
for name in base $pick; do touch $D/deep/$name/ALL_DONE; done
touch $D/deep/ALL_DONE
