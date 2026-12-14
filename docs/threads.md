# Searching with several threads (14 Dec 2026)

The computer searched with one thread on an 8-thread machine, and depth is what both of its goals respond to. So
the engine can now search with several threads that share the table of positions (`weights threads=N`, 1 by
default). **It passed the test fixed for it, and the web computer now searches with 6 threads** (two fewer than the
machine has, if that is less than 6).

## How it works

- Every thread searches the same position and the threads pass work on through the table of positions. The answer
  is the main thread's. Each helper starts on a different order of the moves and every second one a ply deeper.
- The table is lock-free: two words a slot, one checked against the other, so a slot written by two threads at once
  reads as empty. It is also smaller, 64 MB where it was 96 MB, with the same number of slots and the same rule
  for which entry stays.
- A forced win that a helper finds is kept only as a move to try. A helper runs ahead, and the main thread stops at
  the first pass that finds a win, which is the shortest win only because the pass sees no further.
- With one thread the engine searched 60 positions exactly as the build before the change did (move, score, depth
  and positions), with either kind of table.

## What it costs

With several threads the same position can get a different move from run to run. One thread stays the default for
`Computer`, tests, tools and fitting, so a measurement has to ask for more (`--search threads=6`). In a game it
also means that thinking on your time now keeps 6 threads busy instead of one, for up to 30 s a move
(`--threads` and `--ponder-seconds` change that).

## Depth at the clock

150 early positions, idle machine, 1.4 s, mean depth on the 117 with no forced result
(`docs/threads-run1/probe.py depth`):

| Threads | 1 | 2 | 3 | 4 | 6 | 8 |
|---|---|---|---|---|---|---|
| Depth | 11.21 | 11.62 | 11.74 | 11.82 | 12.07 | 12.31 |

## The test (run 1, 14 to 15 Dec)

The rule was fixed before the games and is at the top of `docs/threads-run1/run.sh`: 6 threads is taken only if all
four marks hold. All four did.

| Mark | 1 thread | 6 threads | Verdict |
|---|---|---|---|
| Head to head, 300 games at 1.4 s | 121 wins | 170 wins, 9 draws | passed: 6 ahead on 32 openings, behind on 6 (chance if equal 0.00002) |
| Against the Java engine, 296 games each | 57.8% | 60.8% | passed: no drop. The gap itself could be chance (0.2) |
| Endgame wins 47 plies or more away, 795 positions | 772 (97.1%) | 776 (97.6%) | passed: no more lost. Could be chance (0.42) |
| Moves over 1.5 s against the Java engine | none | none | passed |

Head to head the mean depth on open moves was 15.79 against 14.59.

Against the Java engine, 6 threads also use more of the machine than it does, so that row shows what we gain on
this machine and not that the search is better per core. Neither side had the endgame table or thought on the
opponent's time.

**The machine was not idle throughout, which the run had required.** Jobs from another project ran from 21:30 to
22:40 IST, during the last third or so of the head to head games and the first minutes of the Java games. The games
before them give the same verdict on their own (about 96 openings: 6 ahead on 22, behind on 4, chance 0.0005), and
extra load costs the side with more threads more. The endgame run had the machine to itself.

## The web computer's own setup

The matches built no table for the deal and did no thinking on the opponent's time, so both were timed separately:
4 games, 7 computer moves each, with the other project's jobs still running. With 6 threads the longest move was
1.41 s and none of 28 went over 1.5 s (1 thread: 1.40 s, none). Depth was 12.6 against 12.1, a smaller gain than on
an idle machine. The deal's table was not ready within those 7 moves in either case. It took 53 s to build in a
separate check on the loaded machine. The positions it covers cannot be reached that early, and its build time on an
idle machine with 6 threads pondering has not been measured.

## Checks

104 Rust tests and 159 Python tests pass. The new code was broken on purpose in a copy to see the tests fail. Three
breaks were not noticed at first (a helper's forced result stored as proved, no helpers started, helpers'
positions not counted), so two tests were added or tightened, and all the breaks tried are now caught.

## Seen on the way, not part of this test

The computer often stops before its 1.4 s are used, because it has a cap on positions as well as a clock. In a
trial of 4 games, 40 of the 85 open moves with one thread ended under 1.3 s. Raising the cap may gain something for
nothing, and needs its own match.
