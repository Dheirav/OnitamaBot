# A fuller end to the lookahead (11 Dec 2026)

Step 2 of the list in `NEXT.md` after the thinking-time work: what the search does when a line of lookahead runs
out of depth. The Java engine plays captures and wins out to the end there, while ours played one capture and then
rested on the evaluation. The new ending is what the computer plays since 12:24 IST on 11 Dec 2026, when the engine
was rebuilt with it.

## The short version

- **A bug of my own turned up while I read the code.** The check for "the side to move wins at once" counted a
  Master stepping onto the enemy arch even when its own Student stood on that square, which is not a legal move.
  It is fixed, with a test over 300,000 positions against the real move list.
- **Two things can now change at the end of a line.** Every capture can be played out (`qs=9`), and a side that
  would lose on the spot by doing nothing has to look at all its moves instead of resting on the evaluation
  (`evade`, at most that many times in a line).
- **Selection at depth 6, nine endings, 996 games each:** the current ending scored 53.1% against the Java engine
  and `qs=9 evade=2` scored 63.6%. Three or more answers in a line scored the same as two.
- **Equal thinking time on other openings, 598 games each:** current 55.3%, new 60.4%. Game for game 94 results
  better and 59 worse, a chance of 0.006 if the two were equal.
- **The 1.4 s clock, as the web computer plays, 596 games each:** current 51.8%, new 55.1%. Game for game 88
  better and 67 worse, a chance of 0.11. The rule fixed before it started was that the new ending becomes what the
  computer plays unless it scores below the current one, so it does. At the clock alone the gain is not shown.
- **The gain gets smaller as the search gets deeper:** 10.5 points at depth 6, 5.1 at about depth 11, 3.3 at the
  clock.
- **With the new ending the engine is about level with the Java engine at the clock, or a little ahead:** 320 wins,
  259 losses, 17 draws.

## A bug found on the way

The win check (`wins_now`, now `can_win` in `rust/src/search.rs`) asks whether the mover's Master can reach the
enemy arch or any of its pieces can reach the enemy Master, without making a move list. It did not take the
mover's own pieces off the arch square, so a Master "stepping" onto its own Student there was called a win.

- **How long it was there:** since the win check was added in the evaluation experiments, so every match since then
  had it, in every version of our engine on both sides of a comparison.
- **How much it mattered:** on 1,000 positions from match games the fix changed something in 42 searches, and the
  move or the score in 13. Twelve of those were endgames the search had already called forced, and one was an open
  position. It is rare because a Student has to stand on the enemy arch with the Master one card move away.
- **The fix:** one mask (`& !s.bb[me]`), and `the_win_check_agrees_with_the_move_generator`, which compares the
  check with the real move list on 300,000 positions for both sides.
- **Every arm of every match below has the fix**, so none of the comparisons here measure it.

The web computer has had this bug in every game played against it so far.

## What was built

The end of a line is `Searcher::quiet`. With `qs` at 1 or more it goes like this:

1. **The mover can win at once:** the line is scored as that win.
2. **The other side could win at once if it were its move** (a threat), and `evade` is above 0: the mover may not
   stand still. `Searcher::answer` looks at every one of its moves and scores each by the same routine, with one
   answer fewer left. If no move meets the threat, every reply is a win for the other side and the line comes out
   as lost in two. This works because a move never changes the cards the other side holds, so the threat can be
   asked about without making a move.
3. **Otherwise** the mover may stand on the evaluation, or play a capture, `qs - 1` captures deep in a line. `qs=9`
   is every capture to the end, because a Student taken is gone for good and there are at most eight to take.

Details that matter:

- **An answer does not use up a capture**, and a capture does not use up an answer.
- **A move that brings a position back a third time is a draw before the threat counts.** In `answer` the
  repetition is asked first, as in the main search, and such a value is not stored as the position's own.
- **`evade` is capped at 5 (`MAX_EVADE`).** The five cards need six plies to come back to the same hands, so
  nothing can repeat inside a run of five answers and the run does not have to be kept on the path. The cap is what
  makes that true, and `the_cards_cannot_come_back_to_the_same_hands_in_under_six_plies` checks the fact itself.
- **`evade` only acts with `qs` at 1 or more**, because without the win check there is no threat to see.
- **Off by default.** `Weights::DEFAULT` and `Weights::PLAYING` have `evade: 0`, and with it off the engine gives
  the same searches as the engine with only the arch fix.

Outside the engine: `Computer(search={"qs": 9, "evade": 2})` passes search settings through and records them in
the saved game, and `tools/vs_java.py --search "qs=9 evade=2"` does the same for a timed match.
`tools/search_probe.py` is new: it runs the same positions through several engines or settings and reports depth,
positions, speed and how often the move or result differs.

## What it costs

Measured with `tools/search_probe.py` on 200 positions from match games, with the engine as it ships. The output is
saved in `docs/capture-search-run1/work.txt`. The first two columns come from giving every ending 1,000,000
positions, the last two from searching every ending to depth 8.

| Ending of a line | Depth reached with 1,000,000 positions | Time a position, against current | Positions for depth 8, against current | Time for depth 8, against current |
|---|---|---|---|---|
| One capture deep (`qs=2`, current) | 10.67 | 1.00 | 1.00 | 1.00 |
| Captures to the end (`qs=9`) | 10.82 | 0.99 | 0.83 | 0.92 |
| Answer a threat once (`qs=2 evade=1`) | 10.50 | 0.86 | 1.28 | 1.02 |
| Answer a threat twice (`qs=2 evade=2`) | 10.36 | 0.83 | 1.29 | 1.02 |
| Captures to the end, answer once | 10.50 | 0.86 | 1.11 | 0.97 |
| Captures to the end, answer twice | 10.44 | 0.83 | 1.16 | 0.97 |

- **All of them need about the same time for the same depth**, within 8%. Answering threats looks at more
  positions for a depth, but they are cheap ones at the end of a line, so the two cancel.
- **A position of the new ending takes 0.83 of the time** of a position of the current one here, and took 0.81 on
  the 300 match positions I measured before step 2. That is why the equal-time match gives it 1,235,000 positions
  to the current ending's 1,000,000.
- **The depth column is the same as in the first measurement**, which was made before any match and only printed
  to the terminal. The time column was 0.93, 1.02, 1.00, 0.96 and 0.97 then.

## Step 1: selection at depth 6

Nine endings, each against the Java engine with both held to depth 6, on 498 openings used for nothing before
(seeds from 5000000), both colours. Built-in evaluation table, a table of positions made for each search, no
endgame table, no clock, so the games are the same on any machine.

| Ending of a line | Wins, losses, draws | Score |
|---|---|---|
| `qs=2` (what the computer plays) | 520, 459, 17 | 53.1% |
| `qs=9` | 539, 447, 10 | 54.6% |
| `qs=2 evade=1` | 576, 414, 6 | 58.1% |
| `qs=2 evade=2` | 592, 394, 10 | 59.9% |
| `qs=9 evade=1` | 605, 381, 10 | 61.2% |
| `qs=9 evade=2` | 628, 358, 10 | 63.6% |
| `qs=9 evade=3` | 631, 355, 10 | 63.9% |
| `qs=9 evade=4` | 631, 353, 12 | 64.0% |
| `qs=9 evade=6` (refused by the engine since, the cap is 5) | 630, 354, 12 | 63.9% |

- **Answering a threat is where the gain is.** Captures to the end alone add 1.5 points, which is inside the noise
  of about 1.6 points at 996 games. One answer adds 5, and the two together add more than either.
- **The gain stops at two answers.** Three, four and six played about 95% of the games move for move like two.
- **Chosen: `qs=9 evade=2`,** the simplest of the four at the top. Game for game against the current ending it had
  228 results better and 124 worse.
- **Why this is not the result:** it is the best of nine, at a depth the computer never plays at, and not at equal
  time. No errors or rule disagreements in the 8,964 games.

## Step 2: equal thinking time

The current ending with 1,000,000 positions a move against the new one with 1,235,000, both against the Java
engine held to depth 10, on 299 openings used for nothing before (seeds from 6000000), both colours. The rule fixed
before the run: the new ending goes on if it scores above the current one, the game-for-game split has a chance
below 0.05, and the measured time of the two arms is within 5%.

| Ending of a line | Wins, losses, draws | Score | Mean depth on open positions |
|---|---|---|---|
| `qs=2` (current) | 322, 259, 17 | 55.3% | 11.22 |
| `qs=9 evade=2` | 353, 229, 16 | 60.4% | 11.11 |

- **Game for game:** 94 results better and 59 worse, a chance of 0.006 if the two were equal.
- **Half the size it had at depth 6,** which is what a best of nine and a deeper search should do to it: 5.1
  points here against 10.5 there.
- **The time was not exactly equal, and the rule is only partly met.** The new arm took 4% more time over all moves
  and 7% more on open positions. I do not think 7% of the time explains five points, because in the search
  rebuild 1.4 extra plies at this depth were worth 3.5 points at most, but that is my reasoning and not a
  measurement. The clock
  match makes the time equal by construction and is the one that decides.
- **No errors** or rule disagreements in 1,196 games.

## Step 3: the 1.4 s clock

Both endings as the web computer really plays them: 1.4 s a move for both engines, the table of positions kept
between moves, the built-in evaluation table, no endgame table and no thinking on the opponent's time. 300
openings used for nothing before (seeds from 7000000), both colours, 600 games an arm. The two arms run at the same
time, three processes each, so whatever else the machine does hits both alike.

**The rule, fixed before the run:** the new ending becomes what the computer plays unless it scores below the
current one here. How much it gains at the clock is whatever this match says, with its noise.

It ran from 03:05 to 05:11 IST and 298 of the 300 openings gave games.

| Ending of a line | Wins, losses, draws | Score | Mean time a move | Mean depth on open positions |
|---|---|---|---|---|
| `qs=2` (current) | 301, 279, 16 | 51.8% | 0.89 s | 14.25 |
| `qs=9 evade=2` | 320, 259, 17 | 55.1% | 0.85 s | 14.22 |

- **By the rule it is in.** The new ending scored above the current one, so `Weights::PLAYING` is now
  `qs: 9, evade: 2`.
- **At the clock alone the gain is not shown.** Game for game 88 results were better, 67 worse and 441 the same, a
  chance of 0.11 if the two were equal. 3.3 points is about what the noise of 596 games an arm can produce.
- **The two matches on fresh openings point the same way.** Together they have 182 results better and 126 worse, a
  chance of 0.002. Step 2 gave the new arm 4% to 7% more time, so that figure leans a little its way.
- **The gain shrinks with depth:** 10.5 points with both engines at depth 6, 5.1 at about depth 11, 3.3 at the
  clock where open positions reach about depth 14. My reading is that a deeper search sees more of the threats by
  itself, so there is less left for the end of the line to catch. It did not vanish the way the card features did.
- **The time was equal.** On open positions 1.39 s and 1.37 s a move, and the Java engine took 0.97 s a move against
  both. The new ending looks at more positions in that time (6.6 million against 5.8 million on open positions) for
  the same depth.
- **The machine was short of memory while this ran** (another job beside it, 4.9 GB in swap at 04:24 IST). The
  Java engine's longest move took 3.3 s in one arm and 6.9 s in the other, where its limit is 1.4 s. Both arms ran
  at the same time, so it hit both alike, and ours never went past 1.45 s.
- **Against the Java engine itself:** with the new ending 320 wins to 259 losses, a chance of 0.013 if the two
  engines were level. With the current ending 301 to 279, which is level. The last clock figure before this was
  46.4% (the first fitted table, 400 games, other openings), and since then came the second fitted table, the table
  kept between moves and the arch fix, which this match does not separate.
- **No errors** or rule disagreements in 1,192 games.

## What shipped, and the check on it

- `Weights::PLAYING` in `rust/src/eval.rs` is `qs: 9, evade: 2`, and the main engine was rebuilt at 12:24 IST.
- **It is the engine that was measured.** On 400 positions from the clock match the rebuilt engine with
  `weights playing` gave the same move, score, depth and position count as the build the match used with
  `qs=9 evade=2`, 400 of 400. The engine from before gave the same in 33 of 400.
- **Left alone on purpose:** the `--weights` default of `tools/vs_java.py` (`qs=2`, no `evade`), so that the run
  scripts under `docs/` still play the games they played. `tools/compare.py` now compares against the new settings.
- **The web server was down when this was written** (stopped during the night for lack of memory), so no game
  against a person has been played with the new ending or with the arch fix.

## Tests and deliberate breaks

- **Rust:** 93 tests pass on the new default. New ones compare the end of the lookahead with a
  plain version that makes move lists and has no window, check that standing still under a threat is what the
  setting stops, that a third repetition in an answer is a draw, and that 287 forced results the fuller ending
  announces past the search depth (253 wins, 34 losses) are all confirmed by a plain deeper search.
- **Python:** 148 tests pass against the rebuilt engine, three of them new (`tests/test_capture_search.py`).
- **Deliberate breaks, first run:** on an earlier form of the code it got through 13 breaks before I stopped it.
  Twelve were noticed and one was not: a shortcut in `answer` that could never change a value. I removed that branch
  and one like it.
- **Deliberate breaks, final code:** 19 ways of breaking it in a copy, and a test noticed all 19
  (`docs/capture-search-run1/breaks.log`, the list is `mutate_capture.py` beside it). One of them, answers that are
  not counted down, was noticed because the test run overflowed its stack and aborted, not because a test failed
  with a message. That is a weaker kind of catch.

## Limits

- **One opponent.** Every number is against the Java engine, and no person has played the new ending.
- **The selection was a best of nine**, and it used a build from before the repetition was asked first in `answer`.
  Steps 2 and 3 use the corrected code.
- **Step 2's time was 4% to 7% in the new ending's favour**, as said above.
- **Random openings** and random deals of the 16 original cards.

## Files

- `rust/src/search.rs` (`can_win`, `quiet`, `answer`), `rust/src/eval.rs` (`evade`, `MAX_EVADE`)
- `onitama/computer.py` (`search=`), `tools/vs_java.py` (`--search`), `tools/search_probe.py`
- `tests/test_capture_search.py`
- `docs/capture-search-run1/`: `run.sh` and `run-more.sh` (step 1, `select/`), `equal-time.sh` (step 2),
  `clock.sh` (step 3), each with its rule written at the top before the run, and `finish.sh` (the saved work
  table `work.txt` and the deliberate breaks `breaks.log`)
- Source before this work: `archive/2026-12-11-before-capture-search.tar.gz`
