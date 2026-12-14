#!/bin/bash
# Round 2, third step (10 Dec 2026, 23:06 IST). The check on 500 unused openings (confirm/) gave, at depth 6, 988 games each:
#   ref 48.5% (476-505-7), both-loose 50.2% (492-488-8), both-looser 50.9%, gen2-loose 50.8%
# Against ref on the same openings both-loose made 155 results better and 136 worse (chance 0.29). So its gain shrank
# from 4.4 points on the selection openings to 1.7 here, which is what picking the best of four does.
# A gain that small cannot be settled at the 1.4 s clock in an evening (200 games have 3.5 points of noise).
# So this step asks the question that matters most, whether the gain is still there when the search is deeper,
# because the card features of the morning lost theirs with depth: both engines held to depth 10, ref and both-loose,
# 500 openings used for nothing before (seeds from 3000000). The two tables cost the same per position, so equal depth
# is equal time between them.
# Rule, fixed before the run: the built-in table changes to both-loose only if it scores above ref here AND the sign
# test over this set and the confirm set together (the two sets it was not chosen on) gives a chance below 0.05.
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/pst-run4
export ONITAMA_ENGINE=$S/engine-pst2
mkdir -p $D/deep; touch $D/deep/started
for name in ref both-loose; do mkdir -p $D/deep/$name; for i in 0 1 2 3; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/deep/$name --openings 500 --seed 3000000 --shard $i/4 --classes $S/javaout2 --depth 10 \
      --weights "qs=2 tt=1" --pst $D/$name.txt > $D/deep/$name/run-$i.log 2>&1 &
  done; done; wait
for name in ref both-loose; do touch $D/deep/$name/ALL_DONE; done
touch $D/deep/ALL_DONE
