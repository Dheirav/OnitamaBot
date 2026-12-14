#!/bin/bash
# Third round of fitting (14 Dec 2026): do the numbers that go by where a Master is from a piece predict results
# better than the square table alone? (rust/src/pst.rs has what they are.) Same 200,000 games and the same options
# as the table in the engine (docs/pst-run4, `both-loose`: 400 steps, l2 0.0001, forced results kept), so the
# only difference between `base` and the others is the new groups of numbers.
#   base        none of them: this must give the engine's table again, with a loss of 0.49329 on the games left out
#   full        all four groups, pulled toward zero as hard as the card numbers (l2-rel 0.0001)
#   rel-plain   only the numbers that do not depend on a card: every piece and the enemy Master, a Student and its own
#   no-opp      without the extras for the cards the enemy holds
#   full-loose  all four, a tenth of the pull      full-tight  all four, ten times the pull
# What is compared here is the loss on the games left out of the fit. That says whether the numbers carry
# information, not whether the engine plays better with them: matches against the Java engine decide that.
#
# A fit uses 6 cores and about 2.5 GB. docs/convert-run3 measures the engine by the clock, so while its timed part
# runs (TABLES_DONE there, no ALL_DONE yet) the fit in hand is put to sleep and no new one is started.
cd /home/dheirav/Code/Onitama
D=/home/dheirav/Code/Onitama/docs/pst-run5
R=/home/dheirav/Code/Onitama/docs/convert-run3
DATA=data/selfplay-1,data/selfplay-2
timed() { [ -f $R/TABLES_DONE ] && [ ! -f $R/ALL_DONE ]; }
stamp() { while IFS= read -r line; do printf '%s %s\n' "$(date +%s)" "$line"; done; }
fit() {
  name=$1; shift
  [ -f $D/$name.txt ] && return
  while timed; do touch $D/PAUSED; sleep 15; done
  rm -f $D/PAUSED
  $D/bin/tune fit --data $DATA --out $D/$name.part --iters 400 --l2 0.0001 --keep-forced --threads 6 "$@" > >(stamp > $D/fit-$name.log) 2>&1 &
  pid=$!
  asleep=0
  while kill -0 $pid 2>/dev/null; do
    if timed && [ $asleep = 0 ]; then kill -STOP $pid; asleep=1; touch $D/PAUSED; fi
    if ! timed && [ $asleep = 1 ]; then kill -CONT $pid; asleep=0; rm -f $D/PAUSED; fi
    sleep 5
  done
  wait $pid && mv $D/$name.part $D/$name.txt
}
printf '%s\n' full base rel-plain no-opp full-loose full-tight > $D/plan.txt
rm -f $D/ALL_DONE
fit full        --l2-rel 0.0001
fit base        --no-rel
fit rel-plain   --l2-rel 0.0001 --no-rel-cards --no-rel-opp
fit no-opp      --l2-rel 0.0001 --no-rel-opp
fit full-loose  --l2-rel 0.00001
fit full-tight  --l2-rel 0.001
touch $D/ALL_DONE
