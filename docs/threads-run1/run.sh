#!/bin/bash
# Threads, run 1 (14 Dec 2026): should the computer search with 6 threads instead of 1?
#
# On an idle machine, 150 early positions at the 1.4 s clock (probe.py depth), mean depth on the open ones:
#   threads   1      2      3      4      6      8
#   depth   11.21  11.62  11.74  11.82  12.07  12.31
# 6 is tested: most of the gain, two logical cores left for the browser and the page, and a 6-thread game can run
# beside a 1-thread game on this 8-thread machine.
#
# The parts, in order, all with the binaries frozen in bin/:
#   head    6 threads against 1 thread, 150 openings, both colours (300 games), one game at a time
#   java    each of 1 and 6 threads against the Java engine, the same 150 openings, both colours, side by side
#   far     the 795 positions of the conversion test whose win is 47 plies or more away, 1 and 6 side by side
#
# THE RULE, fixed before any of these games. 6 threads becomes what the web computer plays only if ALL hold:
#   1. head: 6 is ahead on more openings than it is behind, with a chance below 0.05 if the two were equal.
#   2. java: the 6-thread arm does not score below the 1-thread arm.
#   3. far: the 6-thread arm does not lose more of those wins: fails only if the positions won by 1 thread alone
#      outnumber those won by 6 alone with a chance below 0.05.
#   4. time: in the java part, the share of 6-thread moves over 1.5 s is not more than 0.1 points above 1 thread's.
# Otherwise it stays on 1 thread. (Against the Java engine 6 threads also use more of the machine than it does, so
# that part shows what we gain on this machine, not that our search is better per core.)
#
# NOTHING ELSE HEAVY MAY RUN ON THE MACHINE WHILE THIS DOES, and the laptop must not sleep.
cd /home/dheirav/Code/Onitama
D=$PWD/docs/threads-run1
T=$PWD/data/tables
export ONITAMA_ENGINE=$D/bin/onitama-engine ONITAMA_BUILD_TABLE=$D/bin/build_table
export ONITAMA_JAVA_CLASSES=$PWD/data/java-engine/classes
rm -f $D/ALL_DONE $D/FAILED
phase() { echo "$1 $(date +%s)" >> $D/phase.txt; }
( while [ ! -f $D/ALL_DONE ]; do
    echo "$(date '+%d %b %H:%M') load $(cut -d' ' -f1-3 /proc/loadavg) available_MB $(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)"
    sleep 60
  done >> $D/load.log ) &
fail() { echo "$1" >> $D/FAILED; touch $D/ALL_DONE; exit 1; }

mkdir -p $D/head $D/java/one $D/java/six
phase head
python3 tools/versus.py run --dir $D/head --openings 150 --seed 9600000 --a threads=6 --b threads=1 > $D/head/run.log 2>&1 || fail head
python3 tools/versus.py report --dir $D/head > $D/head/report.txt 2>&1

phase java
for a in one:1 six:6; do
  python3 tools/vs_java.py run --dir $D/java/${a%:*} --openings 150 --seed 9700000 --no-table --pst built-in \
    --search "threads=${a#*:}" > $D/java/${a%:*}/run.log 2>&1 &
  eval "pid_${a%:*}=$!"
done
wait $pid_one || fail java-one
wait $pid_six || fail java-six
for a in one six; do python3 tools/vs_java.py report --dir $D/java/$a > $D/java/$a/report.txt 2>&1; done
python3 -I tools/pair_matches.py $D/java/one $D/java/six > $D/java/pairs.txt 2>&1

phase far
DEALS=(Horse,Ox,Eel,Cobra,Elephant Tiger,Ox,Crane,Monkey,Dragon Elephant,Mantis,Dragon,Monkey,Tiger Crab,Boar,Goose,Rooster,Crane)
NAMES=(slow131 first mixed slow118)
for a in one six; do mkdir -p $D/far/$a; cp docs/convert-run3/positions.jsonl $D/far/$a/positions.jsonl; done
for i in 0 1 2 3; do
  n=${NAMES[$i]}
  for a in one:1 six:6; do
    python3 tools/convert_test.py run --dir $D/far/${a%:*} --tables $T --player shipped --referee-total 6 --from-plies 47 \
      --deal ${DEALS[$i]} --name $n --search "threads=${a#*:}" > $D/far/${a%:*}/run-$n.log 2>&1 &
    eval "pid_${a%:*}=$!"
  done
  wait $pid_one || fail far-one-$n
  wait $pid_six || fail far-six-$n
done
python3 -I - $D/far > $D/far/compare.txt 2>&1 <<'PY'
import glob, json, math, sys
def load(d):
    return {r["id"]: r["outcome"] == "converted" for f in glob.glob(d + "/results-*.jsonl") for r in map(json.loads, open(f))}
one, six = load(sys.argv[1] + "/one"), load(sys.argv[1] + "/six")
ids = sorted(set(one) & set(six))
o, s = sum(one[i] and not six[i] for i in ids), sum(six[i] and not one[i] for i in ids)
n = o + s
p = min(1.0, 2 * sum(math.comb(n, k) for k in range(max(o, s), n + 1)) / 2 ** n) if n else 1.0
print(f"{len(ids)} positions in both arms (of {len(one)} and {len(six)}): 1 thread won {sum(one[i] for i in ids)}, "
      f"6 threads won {sum(six[i] for i in ids)}; only 1 thread {o}, only 6 threads {s} (chance if equal: {p:.3g})")
PY
phase done
touch $D/ALL_DONE
