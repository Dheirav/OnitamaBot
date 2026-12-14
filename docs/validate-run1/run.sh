#!/bin/bash
cd /home/dheirav/Code/Onitama
for i in 0 1 2 3 4 5; do python3 tools/match_eval.py --a "race=6,atk_master=40,mobility=3,escapes=10,spare_moves=2,qs=2" --b "race=6,atk_master=40,mobility=3,escapes=10,qs=2" --openings 25 --nodes 1000000 --nodes-a 990000 --seed $((900000 + 1000 * i)) > /home/dheirav/Code/Onitama/docs/validate-run1/m1M-$i.log 2>&1 & done
wait
for i in 0 1 2 3 4 5; do python3 tools/match_eval.py --a "race=6,atk_master=40,mobility=3,escapes=10,spare_moves=2,qs=2" --b "race=6,atk_master=40,mobility=3,escapes=10,qs=2" --openings 25 --nodes 12000000 --nodes-a 11880000 --seed $((950000 + 1000 * i)) > /home/dheirav/Code/Onitama/docs/validate-run1/m12M-$i.log 2>&1 & done
wait
touch /home/dheirav/Code/Onitama/docs/validate-run1/ALL_DONE
