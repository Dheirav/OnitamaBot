#!/bin/bash
# Does the computer win the positions it can win? (11 Dec 2026, 15:50 IST) tools/convert_test.py has the method.
# Four deals, the ones whose tables were built and checked before (docs/table-size-match.md):
#   first    Tiger,Ox,Crane,Monkey,Dragon       longest forced result 56 plies
#   mixed    Elephant,Mantis,Dragon,Monkey,Tiger   73 plies
#   slow118  Crab,Boar,Goose,Rooster,Crane        118 plies
#   slow131  Horse,Ox,Eel,Cobra,Elephant          131 plies
# For each deal: up to 100 positions drawn at random for each of seven bands of distance to the win, and the entry
# positions of 600 games the engine plays against itself.
#   1. the tables, one after the other (each uses every core), checked position by position as they are built
#   2. the positions, one process a deal
#   3. the control: a third of the positions with the table given to the engine. It must win every one of them in
#      exactly the table's number of plies, or the test itself is wrong. Two deals at a time, for the memory.
#   4. the test: the computer as the web board runs it (1.4 s a move, the evaluation table, its table of positions
#      kept between moves), without an endgame table and without thinking on the opponent's time. One process a deal.
# Nothing was decided beforehand about what counts as good enough: this is a measurement, not a gate.
cd /home/dheirav/Code/Onitama
D=/home/dheirav/Code/Onitama/docs/convert-run1
T=/tmp/claude-1000/s/560724012794/scratchpad/convert-tables
NAMES=(first mixed slow118 slow131)
DEALS=(Tiger,Ox,Crane,Monkey,Dragon Elephant,Mantis,Dragon,Monkey,Tiger Crab,Boar,Goose,Rooster,Crane Horse,Ox,Eel,Cobra,Elephant)
rm -f $D/ALL_DONE
echo "building the tables" > $D/make.log
python3 tools/convert_test.py tables --tables $T $(printf -- '--deal %s ' "${DEALS[@]}") >> $D/make.log 2>&1
for i in 0 1 2 3; do
  python3 tools/convert_test.py make --dir $D/parts/${NAMES[$i]} --tables $T --deal ${DEALS[$i]} --per-band 100 --games 600 \
    --max-tries 800000 >> $D/make.log 2>&1 &
done
wait
python3 tools/convert_test.py merge --dir $D $D/parts/first $D/parts/mixed $D/parts/slow118 $D/parts/slow131 >> $D/make.log 2>&1
mkdir -p $D/control && cp $D/positions.jsonl $D/control/
for pair in "0 1" "2 3"; do
  for i in $pair; do
    python3 tools/convert_test.py run --dir $D/control --tables $T --player table --deal ${DEALS[$i]} --name ${NAMES[$i]} \
      --shard 0/3 > $D/control/run-${NAMES[$i]}.log 2>&1 &
  done
  wait
done
python3 tools/convert_test.py report --dir $D/control --show 20 > $D/control/report.txt 2>&1
touch $D/control/ALL_DONE
for i in 0 1 2 3; do
  python3 tools/convert_test.py run --dir $D --tables $T --player computer --deal ${DEALS[$i]} --name ${NAMES[$i]} \
    > $D/run-${NAMES[$i]}.log 2>&1 &
done
wait
python3 tools/convert_test.py report --dir $D --show 60 > $D/report.txt 2>&1
touch $D/ALL_DONE
