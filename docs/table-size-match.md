# How much of the endgame table's gain does a small table keep? (10 Dec 2026)

`tools/match_table.py --playing`, same engine with and without the table, `Weights::PLAYING` on both sides, 300
openings (600 games, colours swapped) from seed 400000, the one deal the tables were built for (Tiger, Ox, Crane,
Monkey, Dragon). The same 300 openings were used for all three runs.

| Table | Size | Build | Positions a move | Table engine wins | Score | one-sided p | Its moves changed |
|---|---|---|---|---|---|---|---|
| 2 pieces a side | 9.95 MB | 1.2 s on 8 threads | 100,000 | 320 of 600 (1 draw) | 53.4% | 0.047 | 571 |
| 2 pieces a side | 9.95 MB | 1.2 s | 1,000,000 | 318 of 600 | 53.0% | 0.07 | 613 |
| 3 pieces a side | 1.17 GB | 5.5 min | 100,000 | 358 of 600 | 59.7% | 1e-6 | 1339 |

The table engine announced a forced result on average at ply 19.5 (2 pieces) and 15.0 (3 pieces) against 20.9 and 19.8
for the engine without a table.

**Reading.** A 2-piece table keeps roughly a third of the 3-piece table's gain (3.4 points against 9.7 over 50%). The
2-piece result is borderline: at 300 openings the noise is about 2 points, so it is probably a real small gain, and the
3-piece gain is clearly real. The 3-piece figure with `PLAYING` weights (59.7%) is close to the one measured earlier
with the original weights (about 61%).

**Limits.** One deal. Engine against itself. The 2-piece 100,000 and 1,000,000 results are on the same openings, so
they are not independent evidence of each other. The p-values are a normal approximation that ignores the pairing.

## Third size: 3 pieces a side without the 3v3 slice (10 Dec 2026)

Same 300 openings (600 games, seed 400000), `Weights::PLAYING` on both sides, same deal.

| Table | Size | Build | Positions a move | Table engine wins | Score | one-sided p | Its moves changed |
|---|---|---|---|---|---|---|---|
| 3 pieces a side, at most 5 in all (no 3v3) | 0.21 GB | 39 s on 6 threads | 100,000 | 341 of 600 (1 draw) | 56.9% | about 0.0004 | 1030 |
| 3 pieces a side, at most 5 in all (no 3v3) | 0.21 GB | 39 s | 1,000,000 | 343 of 600 | 57.2% | about 0.0002 | 1068 |

Why leaving out 3v3 is exact: a quiet move keeps the piece counts and a capture only removes a piece, so every move
from a slice lands in the same slice or one with fewer pieces. A cap on a + b is symmetric and downward closed, so no
stored position needs one that was left out. Checked three ways: the forward check found 0 mismatches over 193,854,150
positions, every one of those positions matches the full 1.17 GB table (0 differ), and 50 Rust tests pass (3 new, each
broken on purpose once to see them fail).

**Reading.** It keeps about 70% of the full table's gain at 100,000 positions a move (6.9 points over 50%, against
9.7) for 18% of the size and 12% of the build time, and the gain does not fade at 1,000,000, unlike the 2-piece table's
(53.4% then 53.0%) and unlike the card features that were tried. At 600 games the noise is about 2 points, so I cannot
separate it from the full table's 59.7%.

**Limits.** One deal, engine against itself, the p-values ignore the pairing, and the 100,000 and 1,000,000 runs use
the same openings, so they are not independent evidence of each other. Only this deal has been built: a deal with few
forward moves may have far more draws or longer forced results, and its build time has not been measured. The web
computer still builds the 2-piece table.

## The same table on three other deals (10 Dec 2026)

3 pieces a side, at most 5 in all, `Weights::PLAYING` on both sides, 100,000 positions a move, 300 openings (600 games,
colours swapped, seed 400000). The deal is the only thing that changes, so the openings are different positions in each
row and the rows are not paired with each other. The engine used for these matches is a copy taken before the position
table and trap choice were added.

| Deal (red, blue, spare) | Build | Longest forced result | Table engine wins | Score | Moves changed | Openings skipped as decided |
|---|---|---|---|---|---|---|
| Crab, Boar / Goose, Rooster / Crane | 53 s | 118 plies | 437 of 600 | 72.8% | 2631 | 51 |
| Horse, Ox / Eel, Cobra / Elephant | 47 s | 131 plies | 446 of 600 | 74.3% | 2369 | 54 |
| Elephant, Mantis / Dragon, Monkey / Tiger | 44 s | 73 plies | 357 of 600 | 59.5% | 942 | 359 |
| (the first deal, from above) Tiger, Ox / Crane, Monkey / Dragon | 39 s | 56 plies | 341 of 600 | 56.9% | 1030 | 306 |

**Reading.** The gain does not depend on the first deal, and it is larger on two deals than on the first one. Those two
(slow, sideways cards, and a mixed deal) have the longest forced results and the fewest openings that a search calls
decided at once, so more of each game is played in positions the table covers (it changed 2,369 to 2,631 of the table
engine's moves, against about 1,000 for the others). The chance of each score if the two engines were equal is under
0.0001. That is my explanation for the size, and I have not tested it. The size of the gain is a property of the deal,
and the first deal looks like the low end.

**Limits.** Engine against itself at 100,000 positions a move. The 1,000,000 run was done only on the first deal.
The p-values ignore the pairing. The deals were picked for variety by their card patterns, not drawn at random.
