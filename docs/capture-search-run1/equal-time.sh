#!/bin/bash
# The capture search at the end of the lookahead, step 2: equal thinking time (11 Dec 2026, 02:41 IST).
# Step 1 (nine endings at depth 6, same openings) put `qs=9 evade=2` on top at 63.6% against 53.1% for the ending the
# computer plays, and three or more answers in a line scored the same as two. That was a best of nine at a depth the
# computer never plays at, so here it meets the current ending again:
#   - on 300 openings used for nothing before (seeds from 6000000), both colours, 600 games an arm
#   - with the same thinking time and not the same depth: the current ending gets 1,000,000 positions a move, the new
#     one 1,235,000, because its positions took 0.81 of the time on 300 match positions (tools/search_probe.py)
#   - against the Java engine held to depth 10, as in docs/thinking-time-run1
#   - with the corrected build (a move that repeats a position a third time is a draw before the threat counts)
# Counted in positions, so the load on the machine does not change the games. The time each arm really took is in
# the games, and is checked when it ends.
#
# The rule, fixed before the run: the new ending goes into the engine if it scores above the current one and the
# game-for-game split has a chance below 0.05, with the measured time of the two arms within 5% of each other.
# It then still has to be played at the 1.4 s clock.
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/capture-search-run1
export ONITAMA_ENGINE=$S/engine-qs2
rm -f $D/ALL_DONE
touch $D/equal-time/started
play() { name=$1; nodes=$2; shift 2; mkdir -p $D/equal-time/$name; for i in 0 1 2; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/equal-time/$name --openings 300 --seed 6000000 --shard $i/3 --classes $S/javaout2 \
      --depth 10 --nodes $nodes --pst built-in --weights "$*" > $D/equal-time/$name/run-$i.log 2>&1 &
  done; }
play base 1000000 qs=2 tt=1
play end-answer2 1235000 qs=9 tt=1 evade=2
wait
for name in base end-answer2; do touch $D/equal-time/$name/ALL_DONE; done
touch $D/ALL_DONE
