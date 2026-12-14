#!/bin/bash
# Read-only progress for tools/build_table runs. Usage: table-progress.sh LOGFILE
# Prints the latest PROGRESS line. Only the setup scan has a derivable rate, so ETA appears only then;
# the backward plies have an unknown count (the longest forced result is not known in advance).
log=${1:?usage: table-progress.sh LOGFILE}
[ -f "$log" ] || { echo "PROGRESS: not started"; exit 0; }
if grep -q "^RESULT" "$log"; then
  grep "^RESULT" "$log" | tail -2 | sed 's/^/DONE: /'
  exit 0
fi
last=$(grep "^PROGRESS" "$log" | tail -1)
if [ -z "$last" ]; then echo "PROGRESS: starting"; exit 0; fi
echo "$last"
if echo "$last" | grep -q "setup"; then
  eta=$(echo "$last" | sed -n 's/.*ETA \([0-9]*\)s.*/\1/p')
  [ -n "$eta" ] && echo "ETA: $(TZ=Asia/Kolkata date -d "+${eta} seconds" '+%d %b %H:%M') IST (setup scan only)"
fi
