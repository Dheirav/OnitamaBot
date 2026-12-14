#!/bin/bash
# First fit of the evaluation table (10 Dec 2026). Five ways of fitting it from the same 100,000 self-play games
# (data/selfplay-1), each then played against Bennedich's engine with both held to depth 6, on the same 100 openings
# with both colours as the baseline (docs/vs-java-run3/d6: 62-135-3 = 31.8% with the hand-made evaluation).
#   base            every piece by square only, no per-card numbers
#   cards           with the per-card numbers
#   cards-loose     the same with a weaker pull of the per-card numbers toward zero
#   cards-quiet     fitted only on positions where the side to move cannot capture
#   cards-forced    fitted also on positions where the search already saw a forced result
# The engine and the fitting tool are copies taken when the run started.
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/pst-run1
export ONITAMA_ENGINE=$S/engine-pst1
fit() { name=$1; shift; $S/tune-pst1 fit --data data/selfplay-1 --out $D/$name.txt --threads 6 "$@" > $D/fit-$name.log 2>&1; }
fit base --no-cards
fit cards
fit cards-loose --l2 1e-4
fit cards-quiet --skip-captures
fit cards-forced --keep-forced
touch $D/started
play() { for name in "$@"; do mkdir -p $D/d6-$name; for i in 0 1; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/d6-$name --openings 100 --shard $i/2 --classes $S/javaout2 --depth 6 \
      --weights "qs=2 tt=1" --pst $D/$name.txt > $D/d6-$name/run-$i.log 2>&1 &
  done; done; wait; for name in "$@"; do touch $D/d6-$name/ALL_DONE; done; }
play base cards
play cards-loose cards-quiet
play cards-forced
touch $D/ALL_DONE
