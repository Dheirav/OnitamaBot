#!/bin/bash
# The 3-a-side conversion test again, after two fixes (14 Dec 2026). docs/conversion-test.md, part 2, is the run
# this repeats (docs/convert-run2), and it found two things wrong:
#   * the engine started its 1.4 s clock before it set up its position table, so on a busy machine the first move
#     of a play-out was sometimes searched only a few plies deep. Fixed in the engine (`ready_then_deadline`).
#   * the test's 30-move rule stopped play-outs that were walking a far but certain table win down. Fixed in
#     tools/convert_test.py (`Progress`).
# So this run answers two questions: does the engine fix work under the same load that showed the fault (five
# play-outs at a time, a new engine for each position), and what is the clean figure for the far wins.
#
# The same 3,734 positions as docs/convert-run2, so the two runs can be compared position by position.
# The same player (`--player shipped`: the computer with its own table of at most 5 pieces, 1.4 s a move), the
# same perfect defender, the same referee (the whole 3-a-side table of the deal).
# The engine and the table builder are copies made when the run started (bin/), so the source can be rebuilt
# while this runs. The tables go to data/tables in the project (5.5 GB), not to the scratchpad: the last ones
# went with the session's scratchpad, and they are needed again for every engine change that is tested this way.
# Nothing was decided beforehand about what counts as good enough: this is a measurement, not a gate.
cd /home/dheirav/Code/Onitama
D=/home/dheirav/Code/Onitama/docs/convert-run3
T=/home/dheirav/Code/Onitama/data/tables
export ONITAMA_ENGINE=$D/bin/onitama-engine
export ONITAMA_BUILD_TABLE=$D/bin/build_table
W=5
NAMES=(slow131 first slow118 mixed)
DEALS=(Horse,Ox,Eel,Cobra,Elephant Tiger,Ox,Crane,Monkey,Dragon Crab,Boar,Goose,Rooster,Crane Elephant,Mantis,Dragon,Monkey,Tiger)
rm -f $D/ALL_DONE $D/TABLES_DONE $D/TABLES_FAILED
echo "PROGRESS: 0 of 4 tables built" > $D/make.log
for i in 0 1 2 3; do
  python3 tools/convert_test.py tables --tables $T --deal ${DEALS[$i]} >> $D/make.log 2>&1 &&
  python3 tools/convert_test.py tables --tables $T --deal ${DEALS[$i]} --referee-total 6 >> $D/make.log 2>&1 ||
    { echo "a table did not build" >> $D/make.log; touch $D/TABLES_FAILED $D/ALL_DONE; exit 1; }
  echo "PROGRESS: $((i + 1)) of 4 tables built" >> $D/make.log
done
touch $D/TABLES_DONE
# From here on the clock decides how deep a move is searched, so what else the machine was doing belongs in the
# record. Nothing below waits for this sampler: it ends by itself when ALL_DONE appears.
( while [ ! -f $D/ALL_DONE ]; do
    echo "$(date '+%d %b %H:%M') load $(cut -d' ' -f1-3 /proc/loadavg) available_MB $(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)"
    sleep 60
  done >> $D/load.log ) &
cp docs/convert-run2/make.txt $D/make.txt
cp docs/convert-run2/positions.jsonl $D/positions.jsonl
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
python3 -I tools/convert_breakdown.py $D --against docs/convert-run2 > $D/breakdown.txt 2>&1
touch $D/ALL_DONE
