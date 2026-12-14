#!/bin/bash
# Read-only progress of docs/threads-run1: 300 head-to-head games, 600 games against the Java engine, then 2 x 795
# endgame positions. The ETA is for the games only, from the measured rate of the part that is running.
#   ./tools/threads-progress.sh [--watch]
D=$(cd "$(dirname "$0")/.." && pwd)/docs/threads-run1
count() { cat "$@" 2>/dev/null | wc -l; }
show() {
  local head one six far now elapsed_start part
  head=$(count $D/head/games.jsonl)
  one=$(count $D/java/one/games-*.jsonl); six=$(count $D/java/six/games-*.jsonl)
  far=$(count $D/far/*/results-*.jsonl)
  now=$(date +%s); read -r part elapsed_start < <(tail -1 $D/phase.txt 2>/dev/null)
  echo "PROGRESS: $((head + one + six + far)) of 2490 games and positions"
  echo "  head to head      $head of 300 games"
  echo "  Java, 1 thread    $one of 300 games"
  echo "  Java, 6 threads   $six of 300 games"
  echo "  far wins          $far of 1590 positions"
  [ -z "$part" ] && return
  echo "  running part: $part, for $(( (now - elapsed_start) / 60 )) min"
  if [ $part = head ] && [ $head -gt 3 ]; then
    # The Java part plays its two arms side by side, so it takes about as long as these 300 games.
    echo "ETA: $(date -d "@$(( now + (now - elapsed_start) * (600 - head) / head ))" '+%d %b %H:%M') IST for the games (far wins after that)"
  elif [ $part = java ] && [ $((one < six ? one : six)) -gt 3 ]; then
    local m=$((one < six ? one : six))
    echo "ETA: $(date -d "@$(( now + (now - elapsed_start) * (300 - m) / m ))" '+%d %b %H:%M') IST for the games (far wins after that)"
  fi
  [ -f $D/FAILED ] && echo "FAILED: $(cat $D/FAILED)"
  [ -f $D/ALL_DONE ] && echo "finished"
}
if [ "$1" = --watch ]; then
  while true; do clear; date '+%d %b %H:%M IST'; show; [ -f $D/ALL_DONE ] && break; sleep 30; done
else
  show
fi
