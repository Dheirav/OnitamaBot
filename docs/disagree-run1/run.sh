#!/bin/bash
cd /home/dheirav/Code/Onitama
date +%s > /home/dheirav/Code/Onitama/docs/disagree-run1/started
for i in 0 1 2; do python3 tools/disagree.py run --dir /home/dheirav/Code/Onitama/docs/disagree-run1 --shard $i/3 > /home/dheirav/Code/Onitama/docs/disagree-run1/worker-$i.log 2>&1 & done
wait
python3 tools/disagree.py report --dir /home/dheirav/Code/Onitama/docs/disagree-run1 > /home/dheirav/Code/Onitama/docs/disagree-run1/report.txt 2>&1
touch /home/dheirav/Code/Onitama/docs/disagree-run1/ALL_DONE
