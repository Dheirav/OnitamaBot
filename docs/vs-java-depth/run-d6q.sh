#!/bin/bash
# As d6 (both to nominal depth 6), but ours plays out captures to the end (qs=8) like his capture search does.
# If the score rises to about level, the gap at equal depth is the capture search; if it stays, it is the evaluation.
cd /home/dheirav/Code/Onitama
for i in 0 1; do nice -n 15 python3 tools/vs_java.py run --dir docs/vs-java-depth/d6q --openings 100 --shard $i/2 --classes /tmp/claude-1000/s/560724012794/scratchpad/javaout2 --depth 6 --weights "race=6 atk_master=40 mobility=3 escapes=10 qs=8 tt=1" > docs/vs-java-depth/d6q/run-$i.log 2>&1 & done
wait
touch docs/vs-java-depth/d6q/ALL_DONE
