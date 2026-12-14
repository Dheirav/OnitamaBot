#!/bin/bash
# Thinking time, measured with the engine as it ships (11 Dec 2026, 00:25 IST). Everything is counted in positions,
# nothing is timed, so a busy machine changes how long this takes and not what it finds.
#
# 1. probe/: the saved games against a person replayed (tools/ponder_probe.py), 7,000,000 positions for each reply:
#      cold    a table of positions made for each search (the computer until now)
#      keep    the table kept between moves
#      ponder  keep, and a search on the human's real time for the move before (capped at 30 s, 5,000,000 a second)
# 2. match/: against the Java engine held to depth 10, ours with 1,000,000 positions a move, the built-in evaluation
#    table, 200 openings used for nothing before (seeds from 4000000), 400 games an arm:
#      cold    weights qs=2 tt=1
#      keep    weights qs=2 tt=2
#      ponder  weights qs=2 tt=2, and 3,000,000 positions of thinking ahead after each of our moves
#    The ponder arm does four times the work a move, so it is not a fair fight with the other two: it says what the
#    thinking is worth when the opponent takes three times as long as we do, and it would show a bug that made it worse.
cd /home/dheirav/Code/Onitama
S=/tmp/claude-1000/s/560724012794/scratchpad
D=/home/dheirav/Code/Onitama/docs/thinking-time-run1
export ONITAMA_ENGINE=$S/engine-keep1
for arm in cold keep ponder; do
  python3 tools/ponder_probe.py run --arm $arm --out $D/probe/$arm.jsonl > $D/probe/$arm.log 2>&1 &
done
touch $D/match/started
play() { name=$1; shards=$2; shift 2; mkdir -p $D/match/$name; for i in $(seq 0 $((shards - 1))); do
    nice -n 10 python3 tools/vs_java.py run --dir $D/match/$name --openings 200 --seed 4000000 --shard $i/$shards --classes $S/javaout2 \
      --depth 10 --nodes 1000000 --pst built-in "$@" > $D/match/$name/run-$i.log 2>&1 &
  done; }
play cold 1 --weights "qs=2 tt=1"
play keep 1 --weights "qs=2 tt=2"
play ponder 4 --weights "qs=2 tt=2" --ponder-nodes 3000000
wait
python3 tools/ponder_probe.py report --dir $D/probe > $D/probe/report.txt 2>&1
for name in cold keep ponder; do touch $D/match/$name/ALL_DONE; done
touch $D/ALL_DONE
