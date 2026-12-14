#!/bin/bash
# Second round of fitting the evaluation table (10 Dec 2026).
# Round 1 (docs/pst-run1) fitted the table on games played by the hand-made evaluation at 20,000 positions a move.
# This round plays 100,000 new games with that fitted table at 40,000 positions a move (data/selfplay-2), fits four
# candidate tables, and plays each against Bennedich's engine with both held to depth 6 on 500 openings that were used
# for nothing before (seeds from 1000000, 1,000 games a table), with the round 1 table beside them as the reference.
#   gen2          the new games only
#   both          the old and the new games together
#   both-loose    the same with a tenth of the pull on the per-card numbers
#   both-tight    the same with ten times the pull
#   ref           the round 1 table, docs/pst-run1/cards-forced.txt, which is the one compiled into the engine
# A thousand games has about 1.6 points of noise, against 3.5 for the 200-game matches of round 1.
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/pst-run4
export ONITAMA_ENGINE=$S/engine-pst2
nice -n 10 $S/tune-pst2 games --out data/selfplay-2 --games 100000 --nodes 40000 --threads 6 --seed 20261211 \
  --pst /home/dheirav/Code/Onitama/docs/pst-run1/cards-forced.txt > data/selfplay-2/run.log 2>&1 || exit 1
fit() { name=$1; shift; $S/tune-pst2 fit --out $D/$name.txt --threads 6 --keep-forced "$@" > $D/fit-$name.log 2>&1; }
fit gen2 --data data/selfplay-2
fit both --data data/selfplay-1,data/selfplay-2
fit both-loose --data data/selfplay-1,data/selfplay-2 --l2 1e-4
fit both-tight --data data/selfplay-1,data/selfplay-2 --l2 1e-2
cp docs/pst-run1/cards-forced.txt $D/ref.txt
mkdir -p $D/select; touch $D/select/started
play() { for name in "$@"; do mkdir -p $D/select/$name; for i in 0 1; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/select/$name --openings 500 --seed 1000000 --shard $i/2 --classes $S/javaout2 --depth 6 \
      --weights "qs=2 tt=1" --pst $D/$name.txt > $D/select/$name/run-$i.log 2>&1 &
  done; done; wait; for name in "$@"; do touch $D/select/$name/ALL_DONE; done; }
play ref gen2
play both both-loose
play both-tight
touch $D/select/ALL_DONE $D/ALL_DONE
