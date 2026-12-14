#!/bin/bash
# Round 3, selection (14 Dec 2026). Usage: select.sh NAME...   (table files docs/pst-run5/NAME.txt)
# Each table plays Bennedich's engine with both held to depth 6, on 500 openings that were used for nothing before
# (seeds from 8000000), both colours, so 1,000 games a table and about 1.6 points of noise. `base` is the reference:
# the same fit without the relative numbers, which is the table compiled into the engine.
#
# The rule for which tables play, fixed at 14:25 IST before the last five fits had run: `base`, and the three
# tables with relative numbers that have the lowest loss on the games left out of the fit.
#
# What the rule picked (14:44 IST), by the loss on the games left out: full-looser 0.48374, full-free 0.48386,
# full-loose 0.48394. The others: full 0.48534, no-opp 0.48714, full-tight 0.48828, rel-plain 0.48834, base 0.49329.
# The three picked are nearly one table (they differ only in how hard the new numbers are pulled toward zero), so
# `rel-plain` plays as well, as an extra arm outside the rule: it has no card extras at all, and the question it
# answers is whether the plain offsets alone carry the gain. With five arms the best of them will look better than
# it is, so whatever comes out ahead is played again on openings it was not chosen on.
#
# Equal depth is not equal time. The relative numbers make a position cost more to score, and this match does not
# charge for that, so a table that wins here still has to win at the 1.4 s clock. What this match can do is say no
# cheaply: a table that is not ahead of `base` at equal depth will not be ahead at the clock.
# The search settings are the ones the computer plays with since 11 Dec (qs=9 evade=2), with a fresh table of
# positions for every move (tt=1) so that a game does not depend on what was searched before it.
# Nothing here is timed, so all the tables play at once.
cd /home/dheirav/Code/Onitama
D=/home/dheirav/Code/Onitama/docs/pst-run5
export ONITAMA_ENGINE=$D/bin/onitama-engine
export ONITAMA_JAVA_CLASSES=/tmp/claude-1000/s/871976722738/scratchpad/javaout
[ $# -ge 2 ] || { echo "usage: select.sh NAME NAME..."; exit 1; }
for name in "$@"; do [ -f $D/$name.txt ] || { echo "no table $D/$name.txt"; exit 1; }; done
mkdir -p $D/select; rm -f $D/select/ALL_DONE; touch $D/select/started
pids=""
for name in "$@"; do mkdir -p $D/select/$name; for i in 0 1; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/select/$name --openings 500 --seed 8000000 --shard $i/2 --depth 6 \
      --weights "qs=9 evade=2 tt=1" --pst $D/$name.txt > $D/select/$name/run-$i.log 2>&1 &
    pids="$pids $!"
  done; done
for p in $pids; do wait $p; done
for name in "$@"; do touch $D/select/$name/ALL_DONE; done
touch $D/select/ALL_DONE
