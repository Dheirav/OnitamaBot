#!/bin/bash
# Round 2, second step (10 Dec 2026, 22:55 IST). The selection on the first 500 openings (select/) gave, at depth 6:
#   ref 47.9%, gen2 50.6%, both 47.8%, both-loose 52.3%, both-tight 46.3%   (996 games each)
# Only both-loose stood out (167 results better than ref, 126 worse), and it was the best of four, which flatters it.
# So this step plays it and ref on 500 openings used for nothing before (seeds from 2000000). That part is a clean check.
# The looser pull also predicted the left-out games better (0.4933 against 0.4970), so two more tables ride along:
#   both-looser   old and new games, a hundredth of the first round's pull on the per-card numbers (l2 1e-5)
#   gen2-loose    new games only, a tenth of the pull (l2 1e-4)
# Those two are new candidates, so a good score here is a selection again and not a confirmation.
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/pst-run4
export ONITAMA_ENGINE=$S/engine-pst2
fit() { name=$1; shift; $S/tune-pst2 fit --out $D/$name.txt --threads 6 --keep-forced "$@" > $D/fit-$name.log 2>&1; }
fit both-looser --data data/selfplay-1,data/selfplay-2 --l2 1e-5
fit gen2-loose --data data/selfplay-2 --l2 1e-4
mkdir -p $D/confirm; touch $D/confirm/started
for name in ref both-loose both-looser gen2-loose; do mkdir -p $D/confirm/$name; for i in 0 1; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/confirm/$name --openings 500 --seed 2000000 --shard $i/2 --classes $S/javaout2 --depth 6 \
      --weights "qs=2 tt=1" --pst $D/$name.txt > $D/confirm/$name/run-$i.log 2>&1 &
  done; done; wait
for name in ref both-loose both-looser gen2-loose; do touch $D/confirm/$name/ALL_DONE; done
touch $D/confirm/ALL_DONE
