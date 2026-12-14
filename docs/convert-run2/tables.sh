#!/bin/bash
# Stage 1 of the conversion test one step outside the computer's own table (11 Dec 2026, 21:00 IST).
# tools/convert_test.py has the method, run.sh has the test itself.
# For each of the four deals of docs/convert-run1: the computer's own table (3 a side, at most 5 pieces in all,
# 0.21 GB, there already unless the scratchpad was cleaned) and the whole 3-a-side table that referees (1.17 GB, about
# 6 minutes, checked position by position as it is built). One after the other, because a build uses every core.
# After the first table a small trial runs the whole test end to end on a few positions, so that a mistake in the
# new parts of the tool shows in minutes and not after hours. The trial's numbers are not results.
cd /home/dheirav/Code/Onitama
D=/home/dheirav/Code/Onitama/docs/convert-run2
T=/tmp/claude-1000/s/560724012794/scratchpad/convert-tables
DEALS=(Horse,Ox,Eel,Cobra,Elephant Tiger,Ox,Crane,Monkey,Dragon Crab,Boar,Goose,Rooster,Crane Elephant,Mantis,Dragon,Monkey,Tiger)
rm -f $D/TABLES_DONE $D/TABLES_FAILED $D/ALL_DONE
echo "PROGRESS: 0 of 4 tables built" > $D/make.log
for i in 0 1 2 3; do
  python3 tools/convert_test.py tables --tables $T --deal ${DEALS[$i]} >> $D/make.log 2>&1 &&
  python3 tools/convert_test.py tables --tables $T --deal ${DEALS[$i]} --referee-total 6 >> $D/make.log 2>&1 ||
    { echo "a table did not build" >> $D/make.log; touch $D/TABLES_FAILED $D/ALL_DONE; exit 1; }
  echo "PROGRESS: $((i + 1)) of 4 tables built" >> $D/make.log
  if [ $i = 0 ]; then
    echo "a trial of the whole test on a few positions of the first deal" >> $D/make.log
    X=$D/trial; rm -rf $X; mkdir -p $X/control
    python3 tools/convert_test.py make --dir $X --tables $T --deal ${DEALS[0]} --referee-total 6 --pieces 6 --per-band 6 \
      --games 40 --max-tries 150000 > $X/make.log 2>&1
    cp $X/positions.jsonl $X/control/
    python3 tools/convert_test.py run --dir $X/control --tables $T --player table --referee-total 6 --reuse-player \
      > $X/control/run.log 2>&1
    python3 tools/convert_test.py report --dir $X/control --show 5 > $X/control/report.txt 2>&1
    python3 tools/convert_test.py run --dir $X --tables $T --player shipped --referee-total 6 --workers 4 --limit 24 \
      > $X/run.log 2>&1
    python3 tools/convert_test.py report --dir $X --show 10 --min-pieces 6 > $X/report.txt 2>&1
    touch $X/DONE
    echo "the trial is done, building the other tables" >> $D/make.log
  fi
done
touch $D/TABLES_DONE
