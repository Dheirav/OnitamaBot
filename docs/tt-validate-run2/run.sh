#!/bin/bash
# Rerun of tt-validate-run1 with the time corrected. Run 1 gave A 9,500,000 positions and measured A/B time = 1.18,
# so A is cut to 9,500,000 / 1.18 = 8,050,000. Same openings (seeds) as run 1, so the two runs are directly comparable.
cd /home/dheirav/Code/Onitama
for i in 0 1 2 3 4 5; do python3 tools/match_eval.py --a "race=6,atk_master=40,mobility=3,escapes=10,qs=2,tt=1" --b "race=6,atk_master=40,mobility=3,escapes=10,qs=2" --openings 25 --nodes 12000000 --nodes-a 8050000 --binary /tmp/claude-1000/s/560724012794/scratchpad/tt/engine-tt --seed $((960000 + 1000 * i)) > /home/dheirav/Code/Onitama/docs/tt-validate-run2/m12M-$i.log 2>&1 & done
wait
touch /home/dheirav/Code/Onitama/docs/tt-validate-run2/ALL_DONE
