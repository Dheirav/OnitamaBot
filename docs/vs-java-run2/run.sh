#!/bin/bash
# The web computer's search (12,000,000 positions scaled for the position table, 1.4 s clock) against Bennedich's
# engine at 1.4 s a move, 100 openings each played with both colours, over 2 processes at low priority.
# --no-table: the per-deal endgame table is left out. Its build takes about 40 s and would finish part-way through a
# game of about 50 s, so the colour played second would get it all game and the first would not, and the builds load the
# machine and distort the clocks (the first attempt, docs/vs-java-run1-aborted, hit a load average of 40 that way).
cd /home/dheirav/Code/Onitama
for i in 0 1; do nice -n 10 python3 tools/vs_java.py run --dir docs/vs-java-run2 --openings 100 --shard $i/2 --no-table > docs/vs-java-run2/run-$i.log 2>&1 & done
wait
touch docs/vs-java-run2/ALL_DONE
