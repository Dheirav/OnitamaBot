#!/bin/bash
# Read-only progress for a run made of an equal-depth match (DIR/d6) followed by a timed match (DIR/timed).
# The counter and the ETA are the timed match's own, because it is nearly all of the time: the equal-depth match
# takes a few minutes and a rate measured on it would say nothing about the rest. No scores are shown.
d=${1:?usage: vs-java-steps-progress.sh DIR}
count() { n=$(cat "$1"/games-*.jsonl 2>/dev/null | grep -vc '"skipped": true'); echo "${n:-0}"; }
if [ -f "$d/d6/ALL_DONE" ]; then echo "step 1 of 2, both engines to depth 6: finished ($(count "$d/d6") games)"
else echo "step 1 of 2, both engines to depth 6: $(count "$d/d6") of about 200 games"; fi
# The timed match starts the moment the equal-depth one ends, so that marker is its start time. This used to
# look for DIR/timed/openings, which the run never writes, and so said "has not started" for the whole of step 2.
if [ -f "$d/d6/ALL_DONE" ]; then
  echo "step 2 of 2, 1.4 s a move:"
  "$(dirname "$0")/vs-java-progress.sh" "$d/timed" 100 "$d/d6/ALL_DONE" | grep -v "^ALL DONE"
else
  echo "PROGRESS: 0 of about 200 games (step 2, the timed match, has not started)"
fi
[ -f "$d/ALL_DONE" ] && echo "ALL DONE"
exit 0
