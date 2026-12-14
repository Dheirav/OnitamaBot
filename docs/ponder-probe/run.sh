#!/bin/bash
# Thinking-time probe, first run (11 Dec 2026, 00:25 IST). Replays the 6 saved games against a person and measures the
# depth of each computer reply with 7,000,000 positions (about 1.4 s), under four arms (see tools/ponder_probe.py), and
# for the three arms with a kept table under two rules for entries left by earlier searches:
#   protect  an entry of the search before this one keeps its slot unless the new result is as deep (age 2 gives way)
#   yield    any entry this search has not written or used gives way
# Thinking ahead gets the human's real time for the move, capped at 30 s, at 5,000,000 positions a second.
cd /home/dheirav/Code/Onitama
D=docs/ponder-probe
python3 tools/ponder_probe.py run --arm cold --out $D/cold.jsonl > $D/cold.log 2>&1 &
for old in protect yield; do for arm in keep narrow wide; do
  python3 tools/ponder_probe.py run --arm $arm --old $old --out $D/$arm-$old.jsonl > $D/$arm-$old.log 2>&1 &
done; done
wait
python3 tools/ponder_probe.py report --dir $D > $D/report.txt 2>&1
touch $D/ALL_DONE
