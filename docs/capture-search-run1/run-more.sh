#!/bin/bash
# Step 1 again, three more arms (11 Dec 2026, 02:30 IST). The first six showed the score rising with every step
# (base 53.1%, to-the-end 54.6%, answer1 58.1%, answer2 59.9%, end-answer1 61.2%, end-answer2 63.6%), so the question
# is where it stops. Same openings, same Java depth 6, same engine snapshot, so they add to the same table. That
# makes it a best of nine: whatever comes out on top is confirmed on other openings before it is called better.
#   end-answer3  qs=9 evade=3
#   end-answer4  qs=9 evade=4
#   end-answer6  qs=9 evade=6
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/capture-search-run1
export ONITAMA_ENGINE=$S/engine-qs1
rm -f $D/ALL_DONE
play() { name=$1; shift; mkdir -p $D/select/$name; for i in 0 1; do
    nice -n 10 python3 tools/vs_java.py run --dir $D/select/$name --openings 500 --seed 5000000 --shard $i/2 --classes $S/javaout2 --depth 6 \
      --pst built-in --weights "$*" > $D/select/$name/run-$i.log 2>&1 &
  done; }
play end-answer3 qs=9 tt=1 evade=3; play end-answer4 qs=9 tt=1 evade=4; play end-answer6 qs=9 tt=1 evade=6
wait
for name in end-answer3 end-answer4 end-answer6; do touch $D/select/$name/ALL_DONE; done
touch $D/ALL_DONE
