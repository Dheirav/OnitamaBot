#!/bin/bash
# Conversion test 4 (14 Dec 2026): do the numbers that go by where a Master is help with far endgame wins?
#
# Round 3 of the evaluation (docs/pst-run5) ended at its first step: at depth 6 against the Java engine no table
# with the new numbers scored above the built-in one (65.7% against 64.1 to 65.4%, game for game a chance of 0.3
# to 0.8), so by the rule fixed beforehand the built-in table stays. That match says nothing about the other
# goal, never losing a winnable position, and the new numbers were proposed for exactly the far wins the
# conversion test found. So this run plays the 3,734 positions of docs/convert-run3 twice, at the same time:
#   base   the computer as it ships, with the built-in table
#   rel    the same with docs/pst-run5/full-looser.txt (copied here as rel-table.txt)
# `full-looser` was chosen at 15:05 IST, before this run, as the table with the lowest loss on the games left
# out of the fit. It is not the one with the best match score (that was `rel-plain`, by 1.3 points of noise).
#
# The two arms run side by side, three play-outs each, so the machine's load hits both alike. docs/convert-run3
# ran five at a time on its own, and part 3 of docs/conversion-test.md shows how much the load matters, so its
# numbers are not the baseline here. `base` is.
#
# HOW IT IS JUDGED, fixed before the run: on the 795 positions whose win was 47 plies or more away at the start
# (the built-in table lost 24 of them in run 3), count those won by one arm and not by the other, and take the
# sign test. `rel` is worth something for the endgame only if it wins more of them with a chance below 0.05.
# All positions together are reported beside it. Whatever comes out, the built-in table does not change on the
# strength of this run: the match rule has already decided that, and a gain here is a question for the user.
#
# Both arms use the binaries frozen in bin/ (the build of 14 Dec with the relative numbers in it). `base` has
# none, so it is scored by the short loop and pays nothing for the new code.
# NOTHING ELSE HEAVY MAY RUN ON THE MACHINE WHILE THIS DOES.
cd /home/dheirav/Code/Onitama
D=/home/dheirav/Code/Onitama/docs/convert-run4
T=/home/dheirav/Code/Onitama/data/tables
export ONITAMA_ENGINE=$D/bin/onitama-engine
export ONITAMA_BUILD_TABLE=$D/bin/build_table
DEALS=(Horse,Ox,Eel,Cobra,Elephant Tiger,Ox,Crane,Monkey,Dragon Elephant,Mantis,Dragon,Monkey,Tiger Crab,Boar,Goose,Rooster,Crane)
NAMES=(slow131 first mixed slow118)
rm -f $D/ALL_DONE
for a in base rel control; do cp docs/convert-run3/positions.jsonl $D/$a/positions.jsonl; done
( while [ ! -f $D/ALL_DONE ]; do
    echo "$(date '+%d %b %H:%M') load $(cut -d' ' -f1-3 /proc/loadavg) available_MB $(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)"
    sleep 60
  done >> $D/load.log ) &
# A short control first: with the referee's table the computer must win every position in exactly the table's
# number of plies. One position in ten, because the tables and the tool are the ones run 3 checked in full.
for i in 0 1 2 3; do
  python3 tools/convert_test.py run --dir $D/control --tables $T --player table --referee-total 6 --reuse-player \
    --deal ${DEALS[$i]} --name ${NAMES[$i]} --shard 0/10 > $D/control/run-${NAMES[$i]}.log 2>&1
done
python3 -I - $D/control > $D/control/check.txt 2>&1 <<'PY'
import glob, json, sys
rows = [json.loads(line) for f in glob.glob(sys.argv[1] + "/results-*.jsonl") for line in open(f)]
bad = [r["id"] for r in rows if r["outcome"] != "converted" or r["plies"] != r["d0"]]
print(f"{len(rows)} positions, {len(bad)} not won in exactly the table's number of plies {bad[:10]}")
sys.exit(1 if bad or not rows else 0)
PY
if [ $? != 0 ]; then touch $D/CONTROL_FAILED $D/ALL_DONE; exit 1; fi
touch $D/started
for i in 0 1 2 3; do
  n=${NAMES[$i]}
  python3 tools/convert_test.py run --dir $D/base --tables $T --player shipped --referee-total 6 --workers 3 \
    --deal ${DEALS[$i]} --name $n > $D/base/run-$n.log 2>&1 &
  a=$!
  python3 tools/convert_test.py run --dir $D/rel --tables $T --player shipped --referee-total 6 --workers 3 \
    --deal ${DEALS[$i]} --name $n --pst $D/rel-table.txt > $D/rel/run-$n.log 2>&1 &
  b=$!
  wait $a; wait $b      # by id: a bare `wait` would also wait for the load sampler above
done
for a in base rel; do
  python3 tools/convert_test.py report --dir $D/$a --show 60 --min-pieces 6 --failures $D/$a/failures.jsonl > $D/$a/report.txt 2>&1
done
python3 -I tools/convert_breakdown.py $D/base > $D/base/breakdown.txt 2>&1
python3 -I tools/convert_breakdown.py $D/rel --against $D/base > $D/rel/breakdown.txt 2>&1
python3 -I - $D > $D/far.txt 2>&1 <<'PY'
import glob, json, math, sys
def load(d):
    return {r["id"]: r for f in glob.glob(d + "/results-*.jsonl") for r in map(json.loads, open(f))}
base, rel = load(sys.argv[1] + "/base"), load(sys.argv[1] + "/rel")
both = sorted(set(base) & set(rel))
def sign(a, b):
    n, more = a + b, max(a, b)
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(more, n + 1)) / 2 ** n) if n else 1.0
def line(title, ids):
    wb = sum(base[i]["outcome"] == "converted" for i in ids); wr = sum(rel[i]["outcome"] == "converted" for i in ids)
    only_b = sum(base[i]["outcome"] == "converted" and rel[i]["outcome"] != "converted" for i in ids)
    only_r = sum(rel[i]["outcome"] == "converted" and base[i]["outcome"] != "converted" for i in ids)
    print(f"{title:34} {len(ids):5} positions: base won {wb}, rel won {wr}; only base {only_b}, only rel {only_r}"
          f"   (chance of that split if equal: {sign(only_b, only_r):.3g})")
print(f"positions in both arms: {len(both)} of {len(base)} and {len(rel)}")
line("THE JUDGED SET: win 47 plies or more", [i for i in both if base[i]["d0"] >= 47])
line("win 31 to 45 plies", [i for i in both if 31 <= base[i]["d0"] <= 45])
line("win 29 plies or nearer", [i for i in both if base[i]["d0"] <= 29])
line("all positions", both)
line("positions that games reached", [i for i in both if base[i]["source"] == "game"])
PY
touch $D/ALL_DONE
