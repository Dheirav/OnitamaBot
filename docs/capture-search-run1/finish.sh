#!/bin/bash
# The capture search, last step (11 Dec 2026, 12:35 IST): what is still owed after the clock match.
#   1. The work table again, with the engine as it ships, saved this time (work.txt): 200 match positions, six
#      endings, first with 1,000,000 positions each (how deep), then every arm to depth 8 (how much work and time).
#      It runs alone, because the time column is a measurement.
#   2. The deliberate breaks for the final code (breaks.log): 19 ways of breaking it in a copy, to see whether a test
#      notices. It builds in its own folder and never touches rust/target.
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/capture-search-run1
W="race=6 atk_master=40 mobility=3 escapes=10 tt=1"
rm -f $D/FINISH_DONE $D/work.txt $D/breaks.log $D/probe-1.err $D/probe-2.err
probe() { python3 tools/search_probe.py --games docs/thinking-time-run1/match/cold --n 200 --go "$1" \
    --arm "base::$W qs=2" --arm "to-the-end::$W qs=9" --arm "answer1::$W qs=2 evade=1" --arm "answer2::$W qs=2 evade=2" \
    --arm "end-answer1::$W qs=9 evade=1" --arm "end-answer2::$W qs=9 evade=2" 2> $2 >> $D/work.txt; echo >> $D/work.txt; }
date '+started %d %b %H:%M IST' > $D/finish.started
probe 1000000 $D/probe-1.err
probe "4000000000 8" $D/probe-2.err
python3 -I $S/tools/mutate_capture.py > $D/breaks.log 2>&1
touch $D/FINISH_DONE
