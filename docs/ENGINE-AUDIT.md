# Audit of the playing engine (10 Dec 2026)

This audits the engine that the web board plays with: the Rust search and evaluation (`rust/src/search.rs`,
`rust/src/eval.rs`) as `onitama/computer.py` runs it. It says what was measured, what each number means, and what to
change, in order of expected gain. Nothing in the engine was changed for this audit. The cleanup and the search changes came after it, and section 8 has their results. Every experiment ran in a scratch
copy with switches, and the yardstick throughout is Maximilian Bennedich's Java engine, because results against our
own earlier versions misled us before.

## The short version

1. **The evaluation is the weakest part, and it is worth about two plies of search.** With both engines held to the
   same depth, ours scores 32 to 34%. Ours needs depth 8 to be about level with his depth 6.
2. **The search does about five times the work of his for the same depth.** Two standard techniques, tried in the
   scratch copy, remove more than half of that.
3. **Almost half of every move's search is thrown away**, because the clock stops the search in the middle of a pass
   and the engine discards the whole pass.
4. **The rules, the move generator and the win detection are sound.** 1,000 games and 33,527 moves refereed against
   an independent engine with no disagreement.
5. **A lot of the code is not the playing strength**: eight evaluation features that are switched off, the trap choice,
   the fitting and tuning tools.

## 1. Baseline: where the engine stands

All matches are 100 openings (a random deal and 4 random plies), each played with both colours, 200 games, with our
Python rules engine as referee. The "chance" column is the chance of a split at least that lopsided if the two were
equal.

| Match | Ours | Wins, losses, draws | Chance if equal |
|---|---|---|---|
| Same clock, 1.4 s a move, no endgame table (`docs/vs-java-run2`) | 30.0% | 59, 139, 2 | 1e-08 |
| Both to depth 6, no clock (`docs/vs-java-depth/d6`) | 31.8% | 62, 135, 3 | 2e-07 |
| Both to depth 8 (`d8`) | 33.0% | 65, 133, 2 | 2e-06 |
| Both to depth 6, ours with a full capture search, `qs=8` (`d6q`) | 34.0% | 67, 131, 2 | 6e-06 |
| Ours to depth 8, his to depth 6 (`d8v6`) | 55.0% | 108, 88, 4 | 0.17 |

What this shows:

- **Equal time and equal depth give about the same score** (30% against 32 to 34%). So most of the gap is not that he
  searches deeper in the time. It is that at the same depth his engine chooses better moves.
- **The capture search is not the reason.** His search plays out all captures past its nominal depth and ours plays
  one. Giving ours the full capture search moved the score from 31.8% to 34.0%, which is inside the noise (about 3.5
  points at 200 games).
- **That leaves the evaluation.** The last row prices it: two extra plies for us make the match about level (55%, not
  distinguishable from 50%). So his evaluation is worth roughly two plies of our search.
- The two engines do not disagree about who is ahead. Over 3,909 pairs of consecutive moves their scores correlate
  at -0.91 (the scores are from opposite sides), and there was no pair where both thought they were ahead by 0.2 of a
  pawn. In the games ours lost, it knew it was behind in 119 of 125 before he announced a forced win, and it saw its
  own forced loss a median of 14 plies before the end, against 17 for his announcement. **So ours is not blind to
  tactics. It loses by being a little less precise on every quiet move**: its score first sinks below half a pawn
  around ply 23 of a 43-ply game.

A correction to what I said earlier: the match report showed "mean depth 10.3 against 12.0" and I read that as his
tree being smaller. Those means include moves made after a forced result was found, where the depth is small. On open
positions only, ours averages depth 12.1 from 7.21 million positions in 1.39 s, and his 14.4 from 7.20 million in
1.43 s. His figure includes the length of his best line, so the two are not the same measure, but the picture stands:
the same number of positions takes him about two plies further.

## 2. The evaluation

What it is: `material` (100 a piece), `race` (6 per step the Master is closer to the enemy arch), `atk_master` (40),
`mobility` (3 a move), `escapes` (10 per safe Master square). Four hand-picked terms on top of material, with weights
that were first guesses. A tuning run found nothing better within one step of them.

What it lacks, compared with his: any idea of where a piece stands. His evaluation is a table with a score for each
card in hand, game phase (7 of them), piece type and square, thousands of numbers tuned automatically by self-play
(SPSA). Ours scores a Student the same on any square, and knows nothing about which cards are good with which
squares.

Why the earlier evaluation work did not find this: it tested one hand-made feature at a time, at a small budget,
against our own engine. Eight features came out as useless that way. That method cannot find a table of several
hundred numbers, and self-play does not show what an independent opponent punishes.

Smaller points in `eval.rs`:

- `evaluate` computes `reach` twice for each side when `mobility` or `atk_master` and `escapes` are both on, which is
  the playing setting. Computing it once saved 6% of the time at fixed depth.
- With `qs` of 1 or more, `atk_master` can never be positive for the side to move at a leaf, because a position where
  it can take the Master was already scored as a win. So the term only ever says "my Master is attacked". That is
  fine, but the name hides it.
- The module comment in `search.rs` still calls the evaluation "a placeholder" and the table and tie-break "the next
  steps". It is stale.

## 3. The search

Measured on positions from the match where our engine was to move and the result was open, with the web setting
(`race=6 atk_master=40 mobility=3 escapes=10 qs=2 tt=1`).

**Work to reach the same depth.** To nominal depth 10 on the same 30 positions:

| Engine | Positions | Against his |
|---|---|---|
| His | 27.2 million | 1.0 |
| Ours as it is | 140.7 million | 5.2 times in total, 3.5 times per position (geometric mean) |
| Ours with a history table and null-window search (scratch copy) | 48.5 million | 1.8 times in total, 1.7 times per position |

**Where the extra work comes from.** At the web budget of 8.05 million positions, over 40 positions:

| Measure | Value | What it means |
|---|---|---|
| Positions in the unfinished last pass | 44.2% | Discarded. Only a pass that completes is used. |
| Cutoffs that happen on the first move tried | 78.4% | Well-ordered searches are above 90%. |
| The move that cut was: the table's move, a capture, a quiet move | 10.6%, 45.1%, 44.4% | Quiet moves cause as many cutoffs as captures, and they are tried in generation order, with nothing to rank them. |
| Moves generated per node, and searched | 13.0, 3.4 | All 13 are generated and sorted even when the first one cuts. |
| Table probes that find the position | 23.6% | Low. See the index bug below. |
| Table stores refused (slot holds a deeper, different position) | 18.9% | One slot per position and no second "always replace" slot. |
| Time to allocate the table, every move | 41 ms (2.4%) | A 48 MB table is created and cleared for each move, and nothing is carried to the next move. |
| Earlier positions compared per position for the repetition check | 5.8 | A linear scan on every position. |
| Branching per ply (last two finished passes) | 2.61 median | His README says 2 to 3. |

**Speed per position** (production engine, 12 positions, 4 million positions each):

| Setting | Million positions a second |
|---|---|
| Web setting | 5.32 |
| Same without the position table | 8.07 |
| Material and race only, with the table | 6.35 |
| The first engine (material and race, no table, no capture check) | 14.09 |

So the "15.6 million positions a second" in the notes is the first engine. The engine that plays runs at about a
third of that, and the position table is the largest single cost per position (each probe is a cache miss in a 48 MB
table). It still pays for itself, since it won the self-play matches at equal time, but a smaller entry would help.

**What the candidate fixes do**, to depth 10 on 40 positions in the scratch copy (the result moves and scores stayed
the same in 37 or more of 40):

| Change | Positions | Time |
|---|---|---|
| Compute `reach` once in the evaluation | 1.00 | 0.94 |
| History table (rank quiet moves by how often they caused a cutoff) | 0.39 | 0.47 |
| Null-window search (principal variation search) | 0.68 | 0.70 |
| History and null-window together | 0.31 | 0.39 |
| All three | 0.31 | 0.34 |
| Table index fix alone (second sample of 40) | 0.99 | 0.96 |

With branching of 2.6 per ply, a third of the time for the same depth is worth roughly one more ply in the same time.
That is an estimate from the branching figure, not a measured depth.

**Defects found**

- **Half the position table is never used.** `position_key` ends with `| 1` and the slot is chosen by the low bits of
  the key, so only odd slots are ever touched. The table is 2 million slots and 1 million are reachable. The fix
  gained 1 to 2% at depth 10, where the table is not full. It should matter more at the full budget, which I did not
  measure.
- **The unfinished pass is discarded.** If the pass had already finished its first move (the previous best) and found
  a better one, that is real information. His engine uses it.
- **The position budget is not what stops the search.** In the match, 84% of our moves on open positions were stopped
  by the 1.4 s clock, not by the 8.05 million positions. So the "same position always gives the same move" property
  does not hold in practice for the web computer, and the code and documents that promise it are wrong for this
  setting.
- **Known and accepted:** a stored result can miss a repetition that only the current line creates. 40 results in 67
  million were kept out of the table for that reason, so it is rare.

## 4. Things outside the search that cost strength

- **No thinking on your time.** You take 5 to 90 seconds a move and the computer sits idle. His engine ponders on
  several threads. Even a single-thread search of the expected reply during your turn would give the computer many
  times its 1.4 seconds.
- **Nothing is kept between moves.** The table is thrown away after each move, although the next search starts two
  plies down the same tree.
- **The endgame table arrives late.** It takes about 40 seconds to build in the background, which is fine for a game
  against a person and useless in a fast match. It was off in every match above, so these numbers do not include it.

## 5. What is sound, and should be kept

- **Rules and move generation:** five matches, 1,000 games, 33,527 moves, no move by either engine that our referee
  called illegal, and all 16 of his card tables equal ours.
- **Forced results:** ours sees a forced loss about as early as his sees the win, so the win and loss scoring and the
  immediate-win check work.
- **The endgame table:** exact, verified position by position.
- **The tools:** the match harness against the Java engine is now the fastest honest test we have. An equal-depth
  match of 200 games at depth 6 takes about 4 minutes.

## 6. What is dead weight

Measured as not helping, and still in the engine or the tools:

- Eight evaluation features that are switched off: `atk_students`, `advance`, `center`, `hanging`, `hand_power`,
  `spare_power`, `spare_moves`, `guard`, with the `features` command and the test that keeps it in step.
- The trap choice (`trap=1`), about 60 lines and its tests. No measurable effect.
- `tools/fit_eval.py`, `tools/tune.py` and their progress readers, which found nothing.
- The position-count budget as the web computer's main limit, since the clock decides anyway.

## 7. What to do, in order

Each step is tested against the Java engine, at equal depth first (fast, and it isolates judgement from speed) and
then at the 1.4 s clock. A change stays only if it helps there.

1. **Search efficiency (small, measured, low risk).** History table, null-window search, the table's move tried
   before any other is generated, the table index fix, `reach` computed once, and using the unfinished pass. Expected:
   about one more ply in the same time, plus whatever the recovered 44% gives. About 150 lines in `search.rs`.
2. **A tuned evaluation (the big one).** Replace the hand-picked terms with a table of scores per piece type, square
   and game phase, and later per card in hand. Fit the numbers automatically from game results, using positions from
   our games against his engine and from self-play. The target is known: level at equal depth, which is worth about
   two plies. This is days of work, not hours, and most of it is the tuning loop, not the code.
3. **Use your thinking time and keep the table between moves.** Search during the opponent's turn. Against a person
   this is the cheapest large gain, and it needs no change to the evaluation.
4. **Delete the dead weight** listed above, before step 1, so the new code lands in a smaller engine.

What I would not do now: more hand-made features, more self-play weight tuning, bigger endgame tables. Each of those
was tried or measured, and none addresses the two gaps above.

## 8. After steps 1 and 4: what the search changes gave (10 Dec 2026, 18:40 IST)

Step 4 (delete the dead weight) and step 1 (search efficiency) are done. `NEXT.md`, "Cleanup and search rebuild", has
what changed and how it was checked. The outcome against the same yardstick, on the same 100 openings with both
colours (`docs/vs-java-run3`):

| Match | Before | After | What it says |
|---|---|---|---|
| Both engines to depth 6, no clock | 62 wins, 135 losses, 3 draws, 31.8% | 62 wins, 135 losses, 3 draws, 31.8% | 199 of 200 games are the same move for move, with 0.67 times the positions. The search returns the same values with less work. |
| 1.4 s a move each, no endgame table | 59 wins, 139 losses, 2 draws, 30.0% | 66 wins, 132 losses, 2 draws, 33.5% | Not a measured gain. Game for game (same opening, same colour): 22 better, 14 worse, 164 the same, and a split that lopsided has a chance of 0.24 if nothing changed. |

- **The prediction about depth held.** Section 7 expected about one more ply in the same time. In the timed match
  ours reached a mean depth of 13.5 on open positions against 12.1 before, which is 1.4 plies.
- **The score did not follow.** 33.5% against 30.0% is inside the noise of 200 games, and the game-for-game
  comparison gives the same answer. At depth 6, two extra plies were worth 23 points. At depth 12 to 13, 1.4 extra
  plies were worth 3.5 points at most.
- **So finding 1 of the short version is now the whole gap.** Equal depth is still 31.8%, the search no longer
  wastes most of its work, and more depth buys little at this level. The evaluation is what is left, which is step 2
  of section 7.
- **Limits:** the two timed runs were hours apart on a machine with a different load, and both are one opponent, 200
  games and random openings.

## 9. After step 2: the fitted evaluation (10 Dec 2026, 20:40 IST)

Step 2 of section 7, the tuned evaluation, has a first version. `docs/evaluation-table.md` has all of it. Against
the same yardstick:

| Match | Hand-made evaluation | Fitted table |
|---|---|---|
| Both engines to depth 6, the baseline openings | 31.8% | 49.5% |
| Both engines to depth 6, fresh openings | 36.8% | 46.5% |
| 1.4 s a move each, the baseline openings | 33.5% | 50.0% (98 wins, 98 losses, 4 draws) |
| 1.4 s a move each, fresh openings | 35.2% | 42.8% (83 wins, 112 losses, 5 draws) |
| 1.4 s a move each, both sets, 400 games | 34.4% | 46.4% |

- **The audit's reading held.** It said the evaluation was worth about two plies and was the largest gap. A fitted
  evaluation with the same search took the engine from 34% to 46% at the clock, over 400 games.
- **The size is uncertain.** The table was chosen as the best of five on the baseline openings, so the fresh
  openings are the fairer measure. They show a gain of about 10 points at depth 6 and 8 points at the clock, where
  the baseline openings showed 18 and 17. The engine is still behind the Java engine.
- **Second round (23:35 IST):** better data and a weaker pull on the per-card numbers gave a table that scored
  50.1% with both engines held to depth 10, where the first table scored 46.9% on the same openings (994 games
  each). That is 2 to 3 points, it is the built-in table now, and it was not measured at the clock.
- **Thinking on the opponent's time (11 Dec, 01:15 IST):** done, with the table of positions kept between moves.
  The reply is 0.92 plies deeper on the saved games against a person (`docs/thinking-time.md`). That finishes
  section 7. More fitting of this table is unlikely to give much (`docs/evaluation-table.md`, "Second round of
  fitting").

## 10. After the list: the end of the lookahead (11 Dec 2026, 12:30 IST)

Section 1 said the capture search was not the reason for the gap, because playing every capture out moved the score
by 2 points, inside the noise. That held: with the fitted table, captures to the end alone added 1.5 points at
depth 6 (996 games). What the audit did not look at is a side resting on the evaluation while the other side
threatens to win on the spot. Making that side answer the threat is where the gain was (`docs/capture-search.md`).

| Match against the Java engine, each on openings unused before | One capture, then the evaluation | Every capture, and a threat is answered twice in a line |
|---|---|---|
| Both engines to depth 6, 996 games (the best of nine endings) | 53.1% | 63.6% |
| Equal thinking time, Java to depth 10, 598 games | 55.3% | 60.4% |
| 1.4 s a move each, 596 games | 51.8% | 55.1% |

- **It is what the computer plays now**, by a rule fixed before the clock match: unless it scores below.
- **The gain at the clock alone is not shown** (game for game 88 better, 67 worse, chance 0.11), and it shrinks as
  the search gets deeper.
- **Where the engine stands:** about level with the Java engine at the same clock, or a little ahead (320 wins,
  259 losses, 17 draws), where the audit began at 30.0%.
- **A bug the audit missed:** the win check at the end of the lookahead counted a Master stepping onto the enemy
  arch when its own Student stood there. Section 5 called the rules and tactics sound, and the rules were, but this
  check sits in the search and was only compared with the move list on 11 Dec. Fixed, and rare: the move or score
  changed in 13 of 1,000 match positions.

## How these numbers were made

- Matches: `tools/vs_java.py` (`run`, then `report`), with `--depth` for the equal-depth mode. Run scripts are in
  `docs/vs-java-run2/run.sh`, `docs/vs-java-depth/run.sh` and `run-d6q.sh`.
- Search statistics and the fixed-depth experiments: an instrumented copy of the crate in the scratchpad
  (`/tmp/claude-1000/s/560724012794/scratchpad/audit/`), with the switches `X_HIST`, `X_PVS`, `X_EVAL1`, `X_TTIDX`
  and `X_TTBIG`. It is a scratch copy and may be cleaned up. The audit itself did not change the production engine.
- Limits: one opponent, random openings that are my construction, 200 games a match (about 3.5 points of noise), the
  machine was loaded by other jobs during the timed match (both engines shared that load), and the fixed-depth
  experiments measure work to a depth, not playing strength. The gains in section 3 are not yet match results.
