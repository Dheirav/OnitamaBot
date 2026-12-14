#!/bin/bash
# The web computer (12,000,000 positions with the position table, 1.4 s clock, per-deal endgame table) against
# Bennedich's engine at 1.4 s a move. 100 openings, each played with both colours, split over 3 processes.
cd /home/dheirav/Code/Onitama
for i in 0 1 2; do python3 tools/vs_java.py run --dir docs/vs-java-run1 --openings 100 --shard $i/3 > docs/vs-java-run1/run-$i.log 2>&1 & done
wait
touch docs/vs-java-run1/ALL_DONE
