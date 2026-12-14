#!/bin/bash
# More fits of round 3, added after the first four came in (14 Dec 2026, 14:20 IST). On the games left out the loss
# was 0.48828 with ten times the pull on the relative numbers, 0.48534 with the pull of the card numbers and
# 0.48394 with a tenth of it, so the pull is still costing more than it saves. Two looser ones:
#   full-looser  l2-rel 0.000001        full-free  no pull on the relative numbers at all
# It waits for fits.sh to finish, and like it for the timed part of docs/convert-run3.
#
# Start this with `setsid`. fits.sh was started with nohup only, and when the shell that started it ended, the
# kernel woke the fit that had just been put to sleep (a stopped process in a group that loses its parent gets a
# continue signal), so it ran for about 20 seconds beside the timed play-outs until it was stopped by hand.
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
  while kill -0 $pid 2>/dev/null; do
    # Sent again on every round while the timed part runs: a second stop does nothing, and a wake-up from
    # anywhere else is undone within 5 seconds.
    if timed; then kill -STOP $pid; touch $D/PAUSED; else kill -CONT $pid; rm -f $D/PAUSED; fi
    sleep 5
  done
  wait $pid && mv $D/$name.part $D/$name.txt
}
until [ -f $D/ALL_DONE ]; do sleep 20; done
printf '%s\n' full-looser full-free >> $D/plan.txt
rm -f $D/ALL_DONE
fit full-looser --l2-rel 0.000001
fit full-free   --l2-rel 0
touch $D/ALL_DONE $D/FITS2_DONE
