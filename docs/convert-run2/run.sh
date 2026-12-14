#!/bin/bash
# Does the web computer win the winnable positions it has NO table for? (11 Dec 2026, 21:00 IST)
# docs/conversion-test.md measured the search alone on positions with at most 5 pieces, which the web computer's own
# table covers anyway. This is one step outside that table: positions with 3 pieces a side, where the referee is the
# whole 3-a-side table (built and checked by tables.sh) and the computer plays as it does on the web board, with its
# own table (3 a side, at most 5 in all), 1.4 s a move. tools/convert_test.py has the method.
# The same four deals, and the same numbers of positions, as docs/convert-run1:
#   slow131  Horse,Ox,Eel,Cobra,Elephant       first    Tiger,Ox,Crane,Monkey,Dragon
#   slow118  Crab,Boar,Goose,Rooster,Crane     mixed    Elephant,Mantis,Dragon,Monkey,Tiger
#   2. the positions: up to 100 drawn at random for each of seven bands of distance to the win, and the positions
#      where 600 games the engine plays against itself first have 3 pieces a side. Two deals at a time, because a
#      referee holds 1.17 GB.
#   then a deal at a time, because of that same 1.17 GB:
#   3. the control: a third of the deal's positions with the referee's table given to the engine. It must win every
#      one in exactly the table's number of plies. If it does not, the test is wrong for that deal and is skipped.
#   4. the test: 5 positions at a time against the one referee.
# Not in the test: thinking on the opponent's time (the defender answers at once, so there is none to use).
# Nothing was decided beforehand about what counts as good enough: this is a measurement, not a gate.
#
# RESTARTED on 12 Dec 2026. The first start (11 Dec, 20:44 IST) hung at 21:23 IST after drawing the positions of
# the first two deals: a bare `wait` also waited for the load sampler below, which only ends when the run does.
# It sat idle until it was noticed at 00:19 IST, and no position was played. The fix is to wait for the two
# drawing processes by id. The tables and the first two deals' positions are kept (a deal whose log ends with
# its count is not drawn again), and load.log has a line where the restart begins.
cd /home/dheirav/Code/Onitama
D=/home/dheirav/Code/Onitama/docs/convert-run2
T=/tmp/claude-1000/s/560724012794/scratchpad/convert-tables
W=5
NAMES=(slow131 first slow118 mixed)
DEALS=(Horse,Ox,Eel,Cobra,Elephant Tiger,Ox,Crane,Monkey,Dragon Crab,Boar,Goose,Rooster,Crane Elephant,Mantis,Dragon,Monkey,Tiger)
until [ -f $D/TABLES_DONE ] || [ -f $D/TABLES_FAILED ]; do sleep 10; done
[ -f $D/TABLES_FAILED ] && exit 1
# The clock decides how deep a move is searched, so what else the machine was doing belongs in the record.
echo "$(date '+%d %b %H:%M') restart: the lines above are from the hung first start, with nothing running" >> $D/load.log
( while [ ! -f $D/ALL_DONE ]; do
    echo "$(date '+%d %b %H:%M') load $(cut -d' ' -f1-3 /proc/loadavg) available_MB $(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)"
    sleep 60
  done >> $D/load.log ) &
echo "drawing the positions, two deals at a time (logs: make-NAME.log)" >> $D/make.log
for pair in "0 1" "2 3"; do
  pids=()
  for i in $pair; do
    # Already drawn by the first start: keep it.
    [ -s $D/parts/${NAMES[$i]}/positions.jsonl ] && tail -1 $D/make-${NAMES[$i]}.log | grep -q " positions in " && continue
    python3 tools/convert_test.py make --dir $D/parts/${NAMES[$i]} --tables $T --deal ${DEALS[$i]} --referee-total 6 --pieces 6 \
      --per-band 100 --games 600 --max-tries 800000 > $D/make-${NAMES[$i]}.log 2>&1 &
    pids+=($!)
  done
  # Not a bare `wait`: that also waits for the load sampler above, which is what hung the first start.
  [ ${#pids[@]} -gt 0 ] && wait "${pids[@]}"
done
python3 tools/convert_test.py merge --dir $D $D/parts/slow131 $D/parts/first $D/parts/slow118 $D/parts/mixed >> $D/make.log 2>&1 ||
  { echo "the positions were not made" >> $D/make.log; touch $D/ALL_DONE; exit 1; }
mkdir -p $D/control && cp $D/positions.jsonl $D/control/
for i in 0 1 2 3; do
  n=${NAMES[$i]}
  python3 tools/convert_test.py run --dir $D/control --tables $T --player table --referee-total 6 --reuse-player \
    --deal ${DEALS[$i]} --name $n --shard 0/3 > $D/control/run-$n.log 2>&1
  python3 -I - $D/control/results-$n.jsonl > $D/control/check-$n.txt 2>&1 <<'PY'
import json, sys
rows = [json.loads(line) for line in open(sys.argv[1])]
bad = [r["id"] for r in rows if r["outcome"] != "converted" or r["plies"] != r["d0"]]
print(f"{len(rows)} positions, {len(bad)} not won in exactly the table's number of plies {bad[:10]}")
sys.exit(1 if bad or not rows else 0)
PY
  if [ $? != 0 ]; then
    touch $D/CONTROL_FAILED-$n
    continue
  fi
  python3 tools/convert_test.py run --dir $D --tables $T --player shipped --referee-total 6 --workers $W \
    --deal ${DEALS[$i]} --name $n > $D/run-$n.log 2>&1
done
python3 tools/convert_test.py report --dir $D/control --show 20 > $D/control/report.txt 2>&1
touch $D/control/ALL_DONE
python3 tools/convert_test.py report --dir $D --show 60 --min-pieces 6 --failures $D/failures.jsonl > $D/report.txt 2>&1
touch $D/ALL_DONE
