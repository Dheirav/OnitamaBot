#!/bin/bash
# The capture search at the end of the lookahead, step 1: selection (11 Dec 2026, 02:15 IST).
# Six ways of ending a line, each against the Java engine with both held to depth 6, 500 openings used for nothing
# before (seeds from 5000000), both colours, so 1,000 games an arm. Built-in evaluation table, table of positions
# made for each search (tt=1), no endgame table, no clock: the same on any machine.
#   base         qs=2           one capture deep, then a look for a win at once (what the computer plays)
#   to-the-end   qs=9           every capture to the end
#   answer1      qs=2 evade=1   a side about to lose on the spot must look at all its moves, once in a line
#   answer2      qs=2 evade=2   the same, twice in a line
#   end-answer1  qs=9 evade=1
#   end-answer2  qs=9 evade=2
# The engine is a snapshot with the arch fix in all six arms (docs/capture-search.md).
# The time each arm needs for the same depth was measured within 7% of base (tools/search_probe.py), so equal depth
# is close to equal time here. The winner goes on to depth 10 and to the clock on other openings.
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/capture-search-run1
export ONITAMA_ENGINE=$S/engine-qs1
touch $D/select/started
play() { name=$1; shift; mkdir -p $D/select/$name; for i in 0 1; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/select/$name --openings 500 --seed 5000000 --shard $i/2 --classes $S/javaout2 --depth 6 \
      --pst built-in --weights "$*" > $D/select/$name/run-$i.log 2>&1 &
  done; }
play base qs=2 tt=1; play to-the-end qs=9 tt=1; play answer1 qs=2 tt=1 evade=1
wait
play answer2 qs=2 tt=1 evade=2; play end-answer1 qs=9 tt=1 evade=1; play end-answer2 qs=9 tt=1 evade=2
wait
for name in base to-the-end answer1 answer2 end-answer1 end-answer2; do touch $D/select/$name/ALL_DONE; done
touch $D/ALL_DONE
