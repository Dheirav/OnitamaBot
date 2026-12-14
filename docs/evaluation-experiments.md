# Evaluation experiments

Run on 9 to 10 Dec 2026 with `tools/match_eval.py`. The question: which changes to the engine's evaluation and to
the end of its lookahead win more games, and is the gain still there when both sides get the same time?

## Where the ideas came from

Four subagents each played one game against the engine and wrote a reason for every move
(`tools/agent_game.py`). All four lost. What they reported weighing, most often first:

1. Safety of the Master and the arch, read through the cards each side holds. Three of the four losses were an
   enemy Master stepping onto an empty arch that the player had not counted as reachable.
2. Free captures and recaptures: attackers against defenders on a square.
3. Which card the opponent receives next. Long jumps (Dragon, Tiger, Frog) were named most.
4. Safe squares for each Master, and zugzwang in the Master and Student endings.
5. Setting up a capture one or two moves ahead.
6. Spare waiting moves.

Their own numbers for what each is worth were guesses from one game and were not used. The four game files were
written to the scratchpad and are not kept. Because all four agents were first given the same file name, they
overwrote each other and then moved to private files, so the games are valid but few.

## What was built

`rust/src/eval.rs` is a weighted sum of named features, all "mine minus theirs". The default weights are the original
evaluation exactly (a test checks this). `qs` in the same weights sets the end of the lookahead: 1 asks whether the
side to move wins at once (takes the Master, or steps its Master onto the enemy arch), 2 or more also plays out
captures that many plies.

## Single changes, same positions per move

150 random-deal openings (6 random plies, openings that a 300,000-position search calls decided are skipped), each
played twice with colours swapped, 100,000 positions per move, seeds from 1000. A is the change, B is the original.

| Change | A wins | B wins | pairs A won both / B won both | sign test p | A time / B time |
|---|---|---|---|---|---|
| `qs=1` | 199 | 101 | 62 / 13 | 8e-9 | 1.02 |
| `qs=2` | 211 | 89 | 66 / 5 | 1e-14 | 1.10 |
| `qs=3` | 202 | 98 | 66 / 14 | 3e-9 | 1.10 |
| `atk_master=40` | 195 | 104 | 55 / 10 | 1e-8 | 1.30 |
| `escapes=10` | 203 | 97 | 63 / 10 | 2e-10 | 1.31 |
| `mobility=3` | 200 | 100 | 65 / 15 | 1e-8 | 1.31 |
| `hanging=30` | 152 | 148 | 35 / 33 | 0.9 | 1.30 |
| `atk_students=20` | 127 | 170 | 25 / 46 | 0.017 | 1.31 |

`hanging` did nothing and `atk_students` at weight 20 lost. Neither was tried at another weight.

## Fresh openings (seeds from 5000), same positions per move

| A | B | A wins | B wins | pairs A / B | time A / B |
|---|---|---|---|---|---|
| `PLAYING` | original | 239 | 61 | 90 / 1 | 1.65 |
| `PLAYING` | `qs=2` alone | 194 | 106 | 58 / 14 | 1.49 |
| `qs=2` alone | original | 213 | 87 | 69 / 6 | 1.09 |

`PLAYING` = `qs=2, atk_master=40, escapes=10, mobility=3` (material 100 and race 6 as before).

## Equal time (seeds from 9000)

The richer engine takes up to 65% longer per position, so A was given 60,600 positions per move against B's 100,000
(and 67,100 against `qs=2`). The measured thinking time then came out equal (ratio 1.03 and 1.01).

| A | B | A wins | B wins | pairs A / B | sign test p |
|---|---|---|---|---|---|
| `PLAYING`, 60,600 | original, 100,000 | 229 | 71 | 84 / 5 | 1e-19 |
| `PLAYING`, 67,100 | `qs=2`, 100,000 | 180 | 120 | 46 / 16 | 2e-4 |

## What this does and does not show

- It shows that each of `qs`, `atk_master`, `escapes` and `mobility` wins a clear majority against the original,
  that the combination beats the best single change, and that the result survives equal time and a fresh set of openings.
- The weights are first guesses that happened to win. They are not tuned, and other weights may be better.
- Every comparison is between versions of this engine. It says nothing yet about how the engine does against a
  stronger opponent, or about never losing a winnable position.
- The three ranges of openings differ, but all come from the same method: random plies from a random deal, with
  decided openings skipped. Games that start from a realistic position may behave differently.
- Not tested: the remaining features (`advance`, `center`), other weights, card-value terms, a position memory, and
  a time-based (not position-based) limit.

## Tuning the four weights (10 Dec 2026)

`tools/tune.py` (removed on 10 Dec 2026 with the features it tuned around, so this cannot be re-run as written; the
source is in `archive/2026-12-10-before-cleanup.tar.gz`), run in `docs/tune-run1/` (log in `run.log`, every match in `matches.jsonl`). Each round tried every
one of `race`, `atk_master`, `mobility` and `escapes` one step lower and one step higher, as a 150-opening paired
match (300 games, 100,000 positions a move) against the current best. A change needed 57% in that match and then more
than 50% on 150 fresh openings with 55% or more over both. Steps started at 3, 15, 2 and 5 and were halved each
round that kept nothing.

**Result: nothing was kept in four rounds (32 matches), so the weights are unchanged** (`race 6, atk_master 40,
mobility 3, escapes 10, qs 2`). The best single candidates were `mobility=5` at 56.2% and `escapes=5` at 56.0% in
round 1, both under the 57% gate, and nothing after round 1 passed 54.2%.

**How big the noise is.** The same candidate (`mobility=4` against 3) scored 47.0% in round 2, 48.3% in round 3 and
54.2% in round 4, each on different openings. So 300 games cannot separate changes of less than about 5 points, which
is more than the 3 points I assumed when setting the gates.

**What this shows and does not show.**
- No single step in any of the four weights makes a difference this method can detect, so the first-guess weights are
  not leaving an obvious gain on the table. That is not the same as them being the best: a small gain or a gain from
  moving two weights together would not show up in 300 games.
- It was done at 100,000 positions a move; the web computer plays at 12,000,000. Nothing was changed, so there was no
  larger-budget validation to run.
- The features that are off (`hanging`, `atk_students`, `advance`, `center`) were not tuned here. They would need the
  equal-time protocol above.

## Card-aware features, fitted to search scores and then tested in play (10 Dec 2026)

**Four new features** in `rust/src/eval.rs`, all off by default: `hand_power` (move patterns on the cards in hand,
mine minus theirs), `spare_power` (the same for the spare card the side to move picks up next), `spare_moves` (moves
the side to move would have with the spare card, from where its pieces stand now) and `guard` (Students beside their
own Master). `features` in the engine prints the raw value of every feature; a test checks it against `evaluate`.

**Fit** (`tools/fit_eval.py`, removed on 10 Dec 2026 together with the engine's `features` command and the eight terms
that were never adopted: `atk_students`, `advance`, `center`, `hanging`, `hand_power`, `spare_power`, `spare_moves`,
`guard`. The source is in `archive/2026-12-10-before-cleanup.tar.gz`. Data in `docs/fit-run1/`): 4,800 positions from engine self-play on random deals, each
searched with 3,000,000 positions for a label, positions with a forced result left out, split by game into 3,924 to
fit on and 876 held out. The current weights explained 24% of the held-out labels on all positions and 53% on quiet
ones (no capture available). Adding one feature at a time, held-out gain in points of explained score:
`spare_moves` +4.1 (+3.5 quiet), `hanging` +4.4 (zero quiet, because it needs a capture), `spare_power` +3.5,
`advance` +2.0 (+2.9 quiet), `center` +1.6, `atk_students` +1.2, `guard` +0.4, `hand_power` below zero. `atk_master`
cannot be judged this way, because positions with a Master attack mostly end in a forced result. The labels are the
engine's own search, and positions from one game are correlated, so the t statistics are overstated.

**Matches at equal thinking time** (`tools/compare.py`, 150 openings, 300 games, 100,000 positions a move for the
baseline; candidates were given fewer positions so that the thinking time came out equal). Against `Weights::PLAYING`:

| Candidate | Round 1 (seeds from 600,000) | Round 2, fresh openings (seeds from 800,000) |
|---|---|---|
| `spare_moves=2` | 57.8% | 55.7% |
| `spare_moves` 1 / 3 / 4 / 6 | not run | 51.2% / 54.5% / 51.7% / 52.8% |
| `advance=8` | 46.3% | not run |
| `spare_moves=2, advance=8` | 50.8% | not run |
| `spare_moves=4, advance=15` | 46.7% | not run |
| `hanging=44` | 47.2% | not run |
| refit of every term on all positions | 56.7% | 56.3% |

`spare_moves=2` over both rounds: 340.5 of 600, 56.8%. The features that explained the most search score in the fit
(`advance`, `hanging`) did nothing or hurt in play.

**Validation at larger budgets** (`spare_moves=2` against `Weights::PLAYING`, equal thinking time, 150 openings each,
`docs/validate-run1/`):

| Positions a move | Score | Chance if equal (one-sided) |
|---|---|---|
| 100,000 | 56.8% (600 games, above) | 0.0005 |
| 1,000,000 | 53.7% (161 to 139) | 0.10 |
| 12,000,000 | 47.0% (140 to 158, 2 draws) | 0.85 |

**Conclusion: nothing was adopted and `Weights::PLAYING` is unchanged.** The gain at 100,000 positions a move shrinks
with the budget and is gone at the 12,000,000 the web computer plays with. At 300 games the noise is about 3 points,
so the 12,000,000 result does not show that `spare_moves` hurts, only that there is no sign it helps. A feature that
adds something to a shallow search is largely supplied by the extra depth of a deep one. Tuning at 100,000 positions
was a way to afford many games, and it did not carry over.
