#!/bin/bash
# Second step for the fitted evaluation table (10 Dec 2026), for the two best tables of docs/pst-run1.
#   fresh   both engines to depth 6 on 100 openings that no table was chosen on (seed 880000), with the hand-made
#           evaluation on the same openings beside them. Five tables were tried in run 1 and the best of five looks
#           better than it is, so this is the check that the gain is not the choosing.
#   timed   1.4 s a move each, no endgame table, the same 100 openings and settings as the baselines
#           (docs/vs-java-run2: 30.0% before the search rebuild, docs/vs-java-run3/timed: 33.5% after it).
#           The two timed matches run at the same time, so four games share the machine where the baselines had two.
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/pst-run2
T=/home/dheirav/Code/Onitama/docs/pst-run1
export ONITAMA_ENGINE=$S/engine-pst1
touch $D/fresh/started
d6() { name=$1; shift; mkdir -p $D/fresh/$name; for i in 0 1; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/fresh/$name --openings 100 --seed 880000 --shard $i/2 --classes $S/javaout2 --depth 6 "$@" > $D/fresh/$name/run-$i.log 2>&1 &
  done; }
d6 handmade
d6 cards --weights "qs=2 tt=1" --pst $T/cards.txt
wait; touch $D/fresh/handmade/ALL_DONE $D/fresh/cards/ALL_DONE
d6 cards-forced --weights "qs=2 tt=1" --pst $T/cards-forced.txt
wait; touch $D/fresh/cards-forced/ALL_DONE $D/fresh/ALL_DONE
touch $D/timed/started
for name in cards cards-forced; do mkdir -p $D/timed/$name; for i in 0 1; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/timed/$name --openings 100 --shard $i/2 --no-table --pst $T/$name.txt > $D/timed/$name/run-$i.log 2>&1 &
  done; done
wait; touch $D/timed/cards/ALL_DONE $D/timed/cards-forced/ALL_DONE $D/timed/ALL_DONE
touch $D/ALL_DONE
