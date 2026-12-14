# Using the time that was wasted (11 Dec 2026)

The last step of the audit's plan (`docs/ENGINE-AUDIT.md`, section 7). Until now the computer started every move
from nothing and sat idle while the human thought. Two changes use that time, and both are on in the web computer
since 01:15 IST on 11 Dec 2026.

## The short version

- **The table of positions is kept between moves.** The engine used to make a new one for every search. Kept alone
  it is worth nothing that can be measured (+0.04 plies), but thinking ahead needs it.
- **The computer thinks while you do.** After its own move it searches the position you are looking at, in the
  background, and stops the moment you move. What it worked out is in the table when it searches its reply.
- **Measured on your 6 saved games, with the time you really took for each move:** its reply reached a mean depth
  of 12.75 where a search from nothing reached 11.83, so **0.92 plies deeper** (48 replies, standard error 0.16).
  Half the replies went deeper, 13 of 48 chose a different move.
- **Against the Java engine** the engine with both changes scored 60.1% where the same engine without them scored
  56.9% (396 games each). That difference is inside the noise. It shows no harm, not a gain.
- **It costs** one processor core for up to 30 seconds of each of your moves, and 96 MB of memory.
  `python3 -m onitama web --ponder-seconds 0` turns the thinking off.
- **The same position no longer always gets the same reply**, because the reply depends on what the engine thought
  about before. `Computer(keep=False)` gives the old behaviour for anything that needs it.

## What was built

**A kept table (`weights tt=2`).** `tt=0` searches without a table of positions and `tt=1` makes one for each
search, both exactly as before: 270 searches gave the same move, score, depth and position count as the engine
from before the change. `tt=2` keeps one table of 2^22 slots (96 MB) for the life of the engine process.

- **When it is emptied.** A stored score is only right for the evaluation it was made with, so new weights, a new
  evaluation table, and loading, building or turning off an endgame table all start from an empty table. A new game
  does not: the table is keyed by the whole position, cards included, so another game's entries are never found.
- **Old entries give way.** Each entry remembers which search last wrote or used it. One that the last two searches
  never touched gives way to anything, where otherwise a slot is only taken by a result at least as deep. Without
  this a deep result about a position the game has left would hold its slot for ever.
- **A forced result from an earlier search is only a hint.** It names the move to try first and is proved again.
  The search stops at the first pass that finds a forced win, and that win is the shortest only because a pass sees
  no further than its own depth. A long win taken from the table in the first pass would hide a shorter one, and
  from move to move the engine could wander between long wins without getting closer. A test plays four forced
  wins out with a kept table and checks the win never gets further away.
- **The kept table's best move is tried first** at the start of a search.

**Thinking on the opponent's time (`ponder <positions> [msec]`).** The engine starts a search of the current
position in a thread and answers at once. Any command ends it before that command is answered, which takes under a
millisecond. `ponder stop` ends it and `ponder wait` lets it run out, and both say how far it got. The next `go`
reports the positions and depth of the thinking it ended, and that goes into the saved game.

**The web session says when.** It starts the thinking after each of the computer's moves, after an undo, and at the
start of a game in which you move first. It stops it when a game ends on your move or the game has no computer. It
never waits for the engine: if a search is still in flight, that one move is simply not thought ahead. The thinking
stops by itself after `ponder_ms` (30 seconds), so a board left open does not keep a core busy.

## How it was measured

**On the saved games (`tools/ponder_probe.py`).** The 6 saved games against a person are replayed move for move.
Before each of the computer's moves the engine gets what it would have had in a real game, and then searches the
position with 7,000,000 positions (about 1.4 s) in every arm. The depth it reaches is the measure. Thinking ahead
gets the time the human really took for that move, capped at 30 s, at 5,000,000 positions a second. Everything is
counted in positions and nothing is timed, so a busy machine changes how long the run takes and not what it finds.
Only replies where the search from nothing was still open are counted, because a forced result ends a search early
at any depth: 48 of the 76 computer moves.

Your moves in those games: 74, with a median of 9.1 s each (a quarter under 6.6 s, a quarter over 17.5 s, none
under 3 s).

**First run, to choose the design (`docs/ponder-probe`).** Two ways of thinking ahead and two rules for old entries:

| Arm | Mean depth | Against a fresh search | Deeper, same, shallower |
|---|---|---|---|
| Fresh table for each search | 11.83 | | |
| Kept, old entries protected for one search | 11.96 | +0.12 | 7, 40, 1 |
| Kept, old entries give way at once | 11.94 | +0.10 | 6, 41, 1 |
| Thinking ahead as a normal search, protected | 12.64 | +0.89 | 27, 19, 1 |
| Thinking ahead as a normal search, give way | 12.68 | +0.94 | 24, 23, 0 |
| Thinking ahead with every move scored exactly, protected | 12.44 | +0.60 | 26, 22, 0 |
| Thinking ahead with every move scored exactly, give way | 12.42 | +0.58 | 28, 19, 1 |

- **The normal search won.** A normal search only works out the reply to the move it thinks best, and proves the
  other moves are no better. So I expected it to be useless whenever you played something else, and built a second
  mode that gives every one of your moves an exact score. That mode reached depth 12.3 where the normal one reached
  14.1 in the same time, and gained less. It gained a ply on most replies, and the normal search gained two or three
  on the moves it expected. The second mode is removed. Its source is `archive/2026-12-11-ponder-experiment.tar.gz`.
- **The rule for old entries made no difference**, so the first one stayed.

**Final run, with the engine as it ships (`docs/thinking-time-run1/probe`):**

| Arm | Mean depth | Against a fresh search | Deeper, same, shallower | Another move chosen |
|---|---|---|---|---|
| Fresh table for each search | 11.83 | | | |
| Kept | 11.88 | +0.04 | 4, 42, 2 | 4 |
| Kept, and thinking on the human's time | 12.75 | +0.92 | 24, 23, 1 | 13 |

- The gain by how long you took: +1.00 under 8 s (21 replies), +0.88 from 8 to 15 s (16), +0.82 over 15 s (11).
- The spread: 1 reply a ply shallower, 23 the same, 8 one ply deeper, 12 two, 3 three, 1 four.
- The thinking itself reached depth 14.3 on average.

**Against the Java engine (`docs/thinking-time-run1/match`).** Ours with 1,000,000 positions a move and the built-in
evaluation table, the Java engine held to depth 10, 198 openings used for nothing before, both colours:

| Arm | Wins, losses, draws | Score | Our depth on open positions |
|---|---|---|---|
| Fresh table for each search | 222, 167, 7 | 56.9% | 11.29 |
| Kept | 232, 157, 7 | 59.5% | 11.53 |
| Kept, and 3,000,000 positions of thinking ahead after each move | 232, 152, 12 | 60.1% | 12.84 |

- Game for game against the first arm: kept made 52 results better and 43 worse (chance 0.41), thinking ahead 61
  better and 47 worse (chance 0.21). Neither is a measured gain.
- The third arm does four times the work a move, so it is not a fair fight. It is there to show a bug that made
  things worse, and there is no sign of one. No rule disagreements or errors in 1,188 games.
- It also repeats what the search rebuild showed: 1.5 plies more at this depth moved the score by about 3 points.

## What was checked in the code

- **Tests:** 86 Rust and 145 Python tests pass. Six of the Rust tests and the 22 tests of
  `tests/test_thinking_time.py` are new.
- **Deliberate breaks:** 28 ways of breaking the new code, one at a time in a copy, and a test noticed every one.
  One (the clock of the thinking ahead being ignored) was noticed only because the test run hung. That test now
  fails in about twenty seconds, and I did not run that break again.
- **End to end:** a session with the real engine, a second of "thinking" before each human move: the reply recorded
  about 4.8 million positions of thinking ahead, and the saved game holds the figures.
- **Not checked:** a session of hours (the search counter wraps after 256 searches, which the rule is written to
  survive and no test runs), a browser, and a second person moving on the same board.

## Limits

- **Depth is not strength.** A ply at depth 12 was worth about 3 points against the Java engine, inside the noise of
  400 games. What it is worth against a person was not measured.
- **One player, six games.** The 0.92 plies comes from your moves and your thinking times. Someone who plays less
  expected moves would get less.
- **The reply depends on the past.** With a kept table a search is no longer a function of its position. The tools
  that need that use `tt=1` or `Computer(keep=False)`. `tools/vs_java.py` in its timed mode now keeps the table, as
  the web computer does, and `--no-keep` gives what every earlier match had.
- **A stored result can miss a repetition** that only the path to it creates. That was already so inside one search
  and is now so from move to move as well.
- **The page does not show it.** Only the saved game says how far the thinking ahead got.

## How to do it again

```
python3 tools/ponder_probe.py run --arm cold --out OUT/cold.jsonl      # also keep and ponder
python3 tools/ponder_probe.py report --dir OUT
python3 tools/vs_java.py run --dir OUT --openings 200 --seed 4000000 --depth 10 --nodes 1000000 --pst built-in \
    --weights "qs=2 tt=2" --ponder-nodes 3000000 --classes /path/to/java/classes
```

`tools/ponder-probe-progress.sh DIR` and `tools/pst-match-progress.sh DIR TOTAL` show progress. The run script with
the exact commands is `docs/thinking-time-run1/run.sh`.
