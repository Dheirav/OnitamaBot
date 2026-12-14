#!/bin/bash
# Read-only progress for tools/match_table.py runs. Usage: match-progress.sh LOGFILE
# The match tool prints "[done/total, Ns left]" after every opening, with the time left measured from the
# rate so far, so the ETA here is derived and not guessed.
log=${1:?usage: match-progress.sh LOGFILE}
[ -f "$log" ] || { echo "PROGRESS: not started"; exit 0; }
if grep -q "games:$" "$log"; then
  grep -A3 "games:$" "$log" | sed 's/^/DONE: /'
  exit 0
fi
last=$(grep -E "^opening" "$log" | tail -1)
[ -z "$last" ] && { echo "PROGRESS: starting (loading the table)"; exit 0; }
done_n=$(echo "$last" | sed -n 's/.*\[\([0-9]*\)\/\([0-9]*\),.*/\1/p')
total=$(echo "$last" | sed -n 's/.*\[\([0-9]*\)\/\([0-9]*\),.*/\2/p')
left=$(echo "$last" | sed -n 's/.*, \([0-9]*\)s left.*/\1/p')
echo "PROGRESS: $done_n of $total openings ($((done_n * 2)) of $((total * 2)) games)"
echo "ETA: $(TZ=Asia/Kolkata date -d "+${left} seconds" '+%d %b %H:%M') IST"
