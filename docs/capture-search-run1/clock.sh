#!/bin/bash
# The capture search at the end of the lookahead, step 3: the 1.4 s clock (11 Dec 2026, 03:05 IST).
# Step 2 (equal thinking time, counted in positions, 598 games an arm on openings unused before) gave the current
# ending 55.3% and the new one 60.4% against the Java engine, 94 results better and 59 worse, chance 0.006. The new
# arm took 4% more time over all moves and 7% more on open positions.
# Here both play as the computer really does, clock and all, so the time is equal by construction:
#   current   --search "qs=2 evade=0"
#   new       --search "qs=9 evade=2"
#   - 1.4 s a move for both engines, 8,050,000 positions at most for ours, the table of positions kept between moves
#   - the built-in evaluation table, no endgame table (its builder would take half the cores at every new deal)
#   - no thinking on the opponent's time: the Java engine has none here either
#   - 300 openings used for nothing before (seeds from 7000000), both colours, 600 games an arm
#   - the two arms run at the same time, three processes each, so whatever else the machine does hits both alike
# The engine is the final code (identical in 800 searches to the build step 2 used).
#
# The rule, fixed before the run: the new ending becomes what the computer plays unless it scores below the current
# one here. How much it gains at the clock is whatever this match says, with its noise.
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/capture-search-run1
export ONITAMA_ENGINE=$S/engine-qs3
rm -f $D/ALL_DONE
touch $D/clock/started
play() { name=$1; shift; mkdir -p $D/clock/$name; for i in 0 1 2; do
    python3 tools/vs_java.py run --dir $D/clock/$name --openings 300 --seed 7000000 --shard $i/3 --no-table --pst built-in \
      --search "$*" > $D/clock/$name/run-$i.log 2>&1 &
  done; }
play current qs=2 evade=0
play new qs=9 evade=2
wait
for name in current new; do touch $D/clock/$name/ALL_DONE; done
touch $D/ALL_DONE
