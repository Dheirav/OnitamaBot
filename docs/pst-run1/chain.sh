#!/bin/bash
# Wait for the self-play games to finish, then run the fits and the matches.
until grep -q "^finished 1" /home/dheirav/Code/Onitama/data/selfplay-1/progress.txt 2>/dev/null; do sleep 5; done
exec /home/dheirav/Code/Onitama/docs/pst-run1/run.sh
