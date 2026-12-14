#!/bin/bash
# Equal-depth matches against Bennedich's engine: no clock, no endgame table, 100 openings each played with both
# colours. They separate "how good is the judgement at the same depth" from "how deep does each get in the time".
#   d6    both search to nominal depth 6        d8    both to depth 8        d8v6  ours to depth 8, his to depth 6
# His capture search still runs past his nominal depth, ours plays out one capture (qs=2), so "equal depth" favours
# his engine a little by construction. That difference is part of what is being measured.
cd /home/dheirav/Code/Onitama
C=/tmp/claude-1000/s/560724012794/scratchpad/javaout2
run() { d=$1; shift; for i in 0 1; do nice -n 15 python3 tools/vs_java.py run --dir docs/vs-java-depth/$d --openings 100 --shard $i/2 --classes $C "$@" > docs/vs-java-depth/$d/run-$i.log 2>&1 & done; wait; touch docs/vs-java-depth/$d/ALL_DONE; }
run d6 --depth 6
run d8 --depth 8
run d8v6 --depth 6 --our-depth 8
touch docs/vs-java-depth/ALL_DONE
