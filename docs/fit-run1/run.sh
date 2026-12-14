#!/bin/bash
cd /home/dheirav/Code/Onitama
date +%s > /home/dheirav/Code/Onitama/docs/fit-run1/started
for i in 0 1 2 3 4 5; do python3 tools/fit_eval.py make --dir /home/dheirav/Code/Onitama/docs/fit-run1 --shard $i/6 --quota 800 > /home/dheirav/Code/Onitama/docs/fit-run1/worker-$i.log 2>&1 & done
wait
touch /home/dheirav/Code/Onitama/docs/fit-run1/ALL_DONE
