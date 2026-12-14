#!/bin/bash
# The position table (tt=1) against the current weights at 12,000,000 positions a move, equal time: A gets 9,500,000
# positions because the 100,000 and 1,000,000 runs measured A at about 87% and 80% of B's positions for the same time.
cd /home/dheirav/Code/Onitama
for i in 0 1 2 3 4 5; do python3 tools/match_eval.py --a "race=6,atk_master=40,mobility=3,escapes=10,qs=2,tt=1" --b "race=6,atk_master=40,mobility=3,escapes=10,qs=2" --openings 25 --nodes 12000000 --nodes-a 9500000 --binary /tmp/claude-1000/s/560724012794/scratchpad/tt/engine-tt --seed $((960000 + 1000 * i)) > /home/dheirav/Code/Onitama/docs/tt-validate-run1/m12M-$i.log 2>&1 & done
wait
touch /home/dheirav/Code/Onitama/docs/tt-validate-run1/ALL_DONE
