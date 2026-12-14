# Virtual-table experiment

Run on 9 Dec 2026 with `tools/virtual_table.py`. The question was which endgame tables are worth building, asked before building any.

## What was measured

The Fanorona solvers (Schadd and others, 2008) pretended a table existed by ending each simulated game as soon as it reached a table position. They then measured how the game's length, branching factor and tree size changed. This does the same for Onitama, and it also counts how much of a game is spent in each piece-count slice, because that is what decides which slices are worth their size.

A slice is "a red pieces against b blue pieces", Masters included. A table of "at most N pieces in total" holds every slice with a + b at most N. State counts are per deal and count every card arrangement and side to move (60 per board), so they are upper bounds: some boards cannot be reached. The 2-bit sizes are before halving by swapping the colours, which would halve them again.

Three samples, all deterministic and repeatable with the commands below:

| sample | command |
|---|---|
| random movers, 500 deals | `python3 tools/virtual_table.py --random --deals 500` |
| the engine against itself, 20,000 positions per move, 300 deals | `python3 tools/virtual_table.py --deals 300 --nodes 20000` |
| the engine against itself, 1,000,000 positions per move, 150 deals | `python3 tools/virtual_table.py --deals 150 --nodes 1000000` |

## What it shows

**The stronger the play, the more of the game is spent in small positions.** That is good for tables, because strong play is the case that matters.

| sample | average game | positions with at most 3 pieces a side |
|---|---|---|
| random movers | 35.3 plies | 11.4% |
| engine, 20,000 per move | 34.1 plies | 26.0% |
| engine, 1,000,000 per move | 46.1 plies | 44.3% |

**Where the strong games are spent** (1,000,000 per move, the most relevant sample):

| slice | share of positions | 2-bit size per deal | verdict |
|---|---|---|---|
| 1v1, 2v1, 1v2, 2v2 | about 18% together | under 0.01 GB | free |
| 3v3 | 19.8% | 0.48 GB | cheap and very busy |
| 2v3, 3v2 | 5.7% | 0.1 GB | cheap |
| 4v4 | 16.0% | 18 GB | possible only with disk and care |
| 3v4, 4v3 | 3.5% | 6 GB | marginal |
| 5v5 | 33.0% | 309 GB | out of reach on this machine |
| 4v5, 5v4 | 2.7% | 154 GB | out of reach |

All slices with at most 3 pieces a side add up to 2.33 billion states, about 0.58 GB, and they hold 44% of everything visited in the strong games. That is the best value found.

**The Fanorona-style table** (1,000,000 per move). "Log10 tree size" is length times log10 of the branching factor, the same crude estimate that paper used. The whole game would be about 46 plies at branching 15, so roughly 54.

| table of at most N pieces in total | 2-bit size | games that reach it | length if stopped there | log10 tree size |
|---|---|---|---|---|
| 4 | 0.01 GB | 67% | 37.5 | 42.9 |
| 5 | 0.14 GB | 83% | 34.8 | 40.2 |
| 6 | 1.41 GB | 90% | 25.5 | 29.9 |
| 7 | 10.5 GB | 97% | 23.9 | 28.1 |
| 8 | 55.9 GB | 97% | 16.5 | 19.4 |
| 9 | 210 GB | 99% | 15.2 | 17.9 |

The gain is very uneven. Going from 5 to 6 pieces cuts the estimate by about 10^10 for 1.3 GB, mostly because it adds the busy 3v3 slice. Going from 6 to 7 cuts it by under 10^2 for 9 GB. Going from 7 to 8 cuts it by about 10^9, but that needs the 4v4 slice, which is 18 GB. Fanorona saw more than 100 times per extra piece, so this is the same kind of effect, but lumpy because the slices are so different in size.

## What this does not show

- **It is a crude estimate, not a proof-tree size.** The real proof needs only one winning reply on the winner's side, so the true tree is far smaller than 10^30. The numbers show the relative value of each table, not how long a solve takes.
- **The games are the engine's own.** They come from a placeholder evaluation and a fixed budget of about depth 10, so they are not optimal play. Games between perfect players could sit in different slices.
- **Whether a table position is a win is not known** until the table is built. The experiment only counts how often a game gets there.
- **The all-pieces slice is untouched.** A third of the strong games' positions are in 5v5, and no table here reaches it.
- **Reachability is not counted.** Some states in these sizes cannot occur in a real game, so the real tables could be smaller. Nobody has measured it for real decks.

## Decision

Build the tables for every slice with at most 3 pieces a side first. They cost about 0.6 GB per deal and cover about 44% of the positions in strong games. Whether they can be built at the start of a game fast enough is the next thing to measure, because 2.3 billion states is more work than the "few seconds" I first assumed. The 4v4 slice (18 GB) comes second and only if disk-based building turns out to be practical. Nothing larger is worth planning for on this machine.
