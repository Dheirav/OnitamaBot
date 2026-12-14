#!/bin/bash
# The search after the rebuild of 10 Dec 2026 (history ordering, null-window search, the table's move tried first, the
# table slot fix, the unfinished pass used) against Bennedich's engine, on the same openings and settings as the
# two baselines it is compared with:
#   d6     both to nominal depth 6, no clock      baseline docs/vs-java-depth/d6: 62-135-3 = 31.8%
#   timed  1.4 s a move each, no endgame table    baseline docs/vs-java-run2:     59-139-2 = 30.0%
# The engine is a copy taken when the run started, so later edits to the code do not change it part-way.
cd /home/dheirav/Code/Onitama
export ONITAMA_ENGINE=/tmp/claude-1000/s/560724012794/scratchpad/engine-new
D=docs/vs-java-run3
for i in 0 1; do nice -n 10 python3 tools/vs_java.py run --dir $D/d6 --openings 100 --shard $i/2 --classes /tmp/claude-1000/s/560724012794/scratchpad/javaout2 --depth 6 > $D/d6/run-$i.log 2>&1 & done
wait; touch $D/d6/ALL_DONE
for i in 0 1; do nice -n 10 python3 tools/vs_java.py run --dir $D/timed --openings 100 --shard $i/2 --no-table > $D/timed/run-$i.log 2>&1 & done
wait; touch $D/timed/ALL_DONE
touch $D/ALL_DONE
