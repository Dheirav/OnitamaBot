#!/bin/bash
# Third step for the fitted evaluation table (10 Dec 2026).
#   timed   1.4 s a move each, no endgame table, on the 100 fresh openings (seed 880000) that no table was chosen
#           on: the hand-made evaluation and the table `cards-forced` side by side. docs/pst-run2/timed gave that
#           table 50.0% on the openings it was also chosen on, so this is the check on the size of the gain.
#           The two matches run at the same time, four games sharing the machine, as in docs/pst-run2/timed.
#   d6      afterwards, both engines to depth 6: the table fitted without the three slow terms
#           (forced-noterms), on both sets of openings, to see what the terms are worth.
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/pst-run3
T=/home/dheirav/Code/Onitama/docs/pst-run1
export ONITAMA_ENGINE=$S/engine-pst1
touch $D/timed/started
timed() { name=$1; shift; mkdir -p $D/timed/$name; for i in 0 1; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/timed/$name --openings 100 --seed 880000 --shard $i/2 --no-table "$@" > $D/timed/$name/run-$i.log 2>&1 &
  done; }
timed handmade
timed cards-forced --pst $T/cards-forced.txt
wait; touch $D/timed/handmade/ALL_DONE $D/timed/cards-forced/ALL_DONE $D/timed/ALL_DONE
mkdir -p $D/d6; touch $D/d6/started
d6() { name=$1; seed=$2; mkdir -p $D/d6/$name; for i in 0 1; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/d6/$name --openings 100 --seed $seed --shard $i/2 --classes $S/javaout2 --depth 6 \
      --weights "qs=2 tt=1" --pst $D/forced-noterms.txt > $D/d6/$name/run-$i.log 2>&1 &
  done; }
d6 noterms-first 770000
d6 noterms-fresh 880000
wait; touch $D/d6/noterms-first/ALL_DONE $D/d6/noterms-fresh/ALL_DONE $D/d6/ALL_DONE
touch $D/ALL_DONE
