# Where the Onitama computer opponent stands (10 Dec 2026, 16:25 IST)

This is a snapshot, not the live handover. `NEXT.md` is the live document and has the detail for each piece. Read this
first if you want to know what is true now, what is only believed, and what to do next.

## The goal

A deterministic computer opponent that never loses a winnable position, sets traps when it is losing, plays both
colours, and thinks for at most 1.5 seconds a move, with no opening book. The honest limit: nobody has solved a 5x5
deal, so "never loses a winnable position" cannot be proved or even fully measured here. What we can do is play the
late game perfectly where a table exists and search as well as possible before that.

## What exists

| Piece | State |
|---|---|
| Rules and cards | Researched from the official rulebook and checked against four independent card sources (the rulebook pictures, the print-and-play sheet, a Go library, and the Java engine's own tables, which match all 16). `RULES.md`. |
| Python engine, terminal UI, web board | Done. The web board uses the game's own artwork (local copy only, not to be published). |
| Rust engine | Matches the Python engine move for move on random games. About 15.6 million positions a second on one thread. |
| Search | Alpha-beta with iterative deepening, a position-count budget (so the same position gives the same move), a 1.4 s clock backstop, a table of positions already seen (`tt=1`), a one-ply capture search at the leaves (`qs=2`), repetition scored as a draw. |
| Evaluation | A handful of hand-picked weights. Four are active: race to the arch, attack on the Master, mobility, Master escape squares. Eight others were tried and left off. |
| Endgame table | Exact. For one deal it holds every position with 3 pieces a side, except 3 against 3, in 0.21 GB and about 40 seconds. The web computer builds it in the background for each deal. |
| Trap choice | Built and tested. No measurable effect, off by default. |
| Game recording | Every web game is saved to `games/` as JSON. `python3 -m onitama games` lists them. |

## How strong is it, in order of how much to trust the evidence

1. **Against its own earlier versions (self-play).** Strong, repeatable gains, with the noise measured. The position
   table scored 58.8% at 100,000 positions a move, 64.0% at 1,000,000 and 66.8% at 12,000,000 (equal time). The
   0.21 GB endgame table scored about 57%. These say nothing about strength against anything else.
2. **Against an independent engine (Bennedich's Java engine, same 1.4 s per move, no endgame table, 100 openings
   each played with both colours).** This is the first test that cannot flatter us. **Final: ours 59 wins, 139 losses,
   2 draws, 30.0%.** At equal depth (both to depth 6 or 8, no clock) ours scores 32 to 34%, and ours at depth 8 against
   his at depth 6 is about level (55%). The report command is `python3 tools/vs_java.py report --dir docs/vs-java-run2`,
   and `docs/ENGINE-AUDIT.md` has all five matches.
   **After the cleanup and the search rebuild (18:40 IST):** 66 wins, 132 losses, 2 draws, 33.5% at the same clock,
   which is not a measured gain (game for game: 22 better, 14 worse, 164 the same), and 31.8% again at depth 6.
   The search is 1.4 plies deeper in the same time, so the gap that is left is the evaluation
   (`docs/vs-java-run3`, and `NEXT.md` under "Cleanup and search rebuild").
   **With the fitted evaluation table (21:36 IST):** 46.4% at the same clock over 400 games on two sets of
   openings, where the hand-made evaluation scored 34.4%. On the first set it was 50.0%, but the table was chosen
   there. On fresh openings it was 42.8% against 35.2%, which is the fairer figure (`docs/evaluation-table.md`).
   **Second round of fitting (23:35 IST):** a table fitted on twice the games with a weaker pull on the per-card
   numbers scored 50.1% with both engines held to depth 10, where the first table scored 46.9% on the same
   openings (994 games each). It is the table the computer plays with now. It was not measured at the clock.
   **Thinking time (11 Dec, 01:15 IST):** the computer keeps its table of positions between moves and thinks while
   the human does. On the saved games its reply is 0.92 plies deeper. Against the Java engine that is not a
   measured gain (60.1% against 56.9%, 396 games each) (`docs/thinking-time.md`).
   **The end of the lookahead (11 Dec, 12:30 IST):** every capture is played out there, and a side that would lose
   on the spot by doing nothing has to answer the threat. At the 1.4 s clock the engine scored 55.1% with it (320
   wins, 259 losses, 17 draws) and 51.8% without it on the same openings, 596 games each. That difference alone is
   not a measured gain (game for game 88 better, 67 worse, chance 0.11), but two earlier matches on other openings
   point the same way. So at the clock the engine is now about level with the Java engine or a little ahead, where
   it started at 30.0%. A bug in my own win check was found and fixed on the way (`docs/capture-search.md`).
3. **Against you.** Three games as red early on, which were reviewed (`NEXT.md`), and as blue games 5, 12 and 13, all
   lost by you (game 5 was not reviewed). Games 12 and 13 were played while a heavy match was loading the machine, so
   the computer was weaker than normal (one move at depth 3 in 1.72 s). They say little about its usual strength.

## What the self-play experiments taught us

- **Worked:** the capture check at the end of the search, the Master-attack term, the position table, the endgame
  table (more so the larger it is, but the 3 against 3 slice costs 82% of the size for a modest extra gain).
- **Did not work, or did not carry over:** tuning the four weights by one step (noise was about 5 points at 300 games,
  nothing passed), eight extra evaluation features, card-aware terms (a gain at 100,000 positions that vanished at
  12,000,000), the trap choice, the larger search depth by itself (the disagreement test found one clear error in 265
  positions).
- **The pattern:** gains found at a small budget often disappear at the real budget, and gains against ourselves
  may not carry over to another engine. Only the second kind of test settles it.

## Why it is behind the Java engine (written before the audit; `docs/ENGINE-AUDIT.md` supersedes this section)

His engine is smaller than ours (about 2,400 lines, 436 of them data, against about 3,500) and does less. The
differences that matter are in the core:

| | Ours | His |
|---|---|---|
| Move ordering | stored best move, wins, captures, then generation order | best move first without generating the rest, wins, captures, then a history table |
| Null-window re-searches | no | yes |
| Table of positions seen | one entry per position | two tiers (depth-preferred and always-replace) |
| Evaluation | about 15 hand-picked weights | thousands of numbers (card, phase, piece type, square) tuned by self-play |
| Capture search at the leaves | one ply | to the end |
| Pondering | no | yes |

The audit measured this afterwards. The evaluation is the larger gap (worth about two plies), and the search does
about five times his work for the same depth, of which a history table and null-window search remove more than half.
The depth figures first quoted here (9.8 against 11.5) included moves made after a forced result was found and were
misleading: on open positions it is 12.1 against 14.4 from the same number of positions, about 7.2 million a move for
both. The speed of 15.6 million positions a second belongs to the first engine. The one that plays runs at about 5.3
million.

Our extras (endgame table, repetition handling, trap choice, repeatable budget) sit on top of that weaker core, which is
the point you made: more code, weaker base.

## What was fixed or learned in this stretch

- **Load pile-up:** `Computer.close()` waited 30 s for a table build and then left the builder engine running, so a
  script that played many games piled up more than ten builders and the load average reached 38. `close()` now kills
  builds in flight and a test covers it (121 Python tests pass). The web server on port 8765 is still running the old
  code and needs a restart to get it. It only matters for scripts that open many games.
- **First Java match aborted:** that distorted run is kept apart in `docs/vs-java-run1-aborted` and is not counted.
  The second run uses no endgame table, two processes and low priority.
- **Progress reader:** `tools/vs-java-progress.sh` now measures its ETA from the run's start and not from the last
  write to the game files.
- **Review script:** the scratchpad review script flips the sign of its "drop" column for games played as blue and
  never flags blunders there. It has not been fixed. For blue games read the numbers as red's side by hand.

## What to do next

1. **Done:** the match finished at 30.0% and the engine was audited (`docs/ENGINE-AUDIT.md`). The audit's order of work replaces the list below where they differ: search efficiency first, then a tuned evaluation, then thinking on the opponent's time.
2. **Done (10 Dec, evening):** the eight switched-off evaluation features, the trap choice and the fitting and
   tuning tools are deleted. The source before the cleanup is in `archive/2026-12-10-before-cleanup.tar.gz`.
3. **Done (10 Dec, evening):** the search has a history table, null-window re-searches, the table's move tried
   first, the table slot fix and use of the unfinished pass. It reaches 1.4 plies more in the same time and the
   score against the Java engine did not move by more than the noise (33.5% against 30.0%).
4. **Done (10 Dec, 20:40 IST), first version:** the evaluation is a table fitted from 100,000 self-play games, by
   square, piece kind, game stage and card in hand. It took the engine from 34% to 46% against the Java engine
   (`docs/evaluation-table.md`). A second round of fitting the same evening added 2 to 3 points at equal depth.
   Next for it: play it yourself. More fitting of this table is unlikely to give much.
5. **Keep** the rules engine, the endgame table, the match tools and the Java yardstick, because they are verified
   and rebuilding them would bring back fixed bugs.
6. **Licence:** his repository has no licence file. Write the techniques from their general descriptions and tune our
   own numbers. Do not copy his code or his tuned table.

Still open and not blocking: playing it as blue again on an idle machine (the web server was restarted on the new
engine at 18:40 IST), the forced-pass
screen in the browser, Safari, Firefox and screen readers.

## Where things are

| What | Where |
|---|---|
| Rules and card research | `RULES.md` |
| Live handover | `NEXT.md` |
| Experiments and their limits | `docs/evaluation-experiments.md`, `docs/search-experiments.md`, `docs/table-size-match.md`, `docs/virtual-table-experiment.md`, `docs/disagreement-test.md` |
| Match against the Java engine | `tools/vs_java.py`, `tools/java/Bridge.java`, `tools/vs-java-progress.sh`, `docs/vs-java-run2/` |
| Self-play match tools | `tools/match_eval.py`, `tools/compare.py`, `tools/match_table.py`, `tools/shard-progress.sh` |
| The Java engine's source and compiled classes | not in the project, and gone with the session's scratchpad each time (twice on 14 Dec 2026), so they have to be made again before a match. Clone github.com/maxbennedich/onitama, then run `javac -nowarn -d OUT` on its `onitama/model`, `ai`, `common`, `tuning`, `ui/console` and top-level `ui/*.java` files (not `ui/gui`, and not `ui/Onitama.java`, which needs it) plus `tools/java/Bridge.java`. Then pass `--classes OUT` to `tools/vs_java.py` or set `ONITAMA_JAVA_CLASSES`. |
| Saved games | `games/` |

## Run commands

- Web board against the computer: `python3 -m onitama web --port 8765`
- Tests: `python3 -m unittest discover -s tests` (121 tests, about 80 seconds) and `cargo test --release` in `rust/`
- List or replay your games: `python3 -m onitama games`, `python3 -m onitama games show N`
- Progress of the Java match: `tools/vs-java-progress.sh docs/vs-java-run2`

## Conversion test (11 Dec, 19:40 IST)

The first direct measurement of "never lose a winnable position", on endgames with at most 5 pieces where the
exact table knows the answer (`docs/conversion-test.md`). With the endgame table, as the web computer plays,
it won 1,251 of 1,251 in the shortest way. Without the table the search won every win of 29 plies or nearer
(2,612 of 2,612) and then fell away: 95.5% at 31 to 45 plies, 74.1% at 47 to 69, 28.8% at 71 or more. So the
table is what covers the far wins, and the search alone can be trusted to about 29 plies in these endgames.
Positions with 6 or more pieces are outside the table and are not measured.

## Conversion test, part 2: 3 pieces a side (12 Dec, 01:17 IST)

The same test one step outside the computer's own table, with the computer playing as it ships and the whole
3-a-side table as referee (part 2 of `docs/conversion-test.md`). With 6 pieces on the board and the engine
already running, none of 2,899 moves gave a win away when the win was 29 plies off or nearer. Further away it
still does: 0.22% of moves at 31 to 45 plies, 0.63% at 47 to 69, 4.17% at 71 or more. By position it won 3,656
of 3,734 (99.1% at 31 to 45 plies, 95.5% at 47 to 69, 84.6% at 71 or more), and 1,189 of 1,195 of the positions
that games reached. Once a capture took it into its own table it made no mistake in 49,236 moves.

The test had two flaws, which move 23 of the 78 failures: a new engine for every position, whose clock starts
before its position table is set up, so 66 first moves were cut short on the busy machine, and a stopping rule
that cut off 4 slow but certain wins. The first is also a small fault in the engine itself, which the web
computer pays on the first move after the server starts. Positions with 7 or more pieces are still not
measured.

## Conversion test, part 3: the same positions after the two fixes (14 Dec, 14:35 IST)

The engine now sets up its position table before the clock starts, and the test's stopping rule no longer cuts
off a slow but certain win. On the same 3,734 positions as part 2:

- No first move was cut short, where part 2 had 66.
- 3,708 were won. Every position within 29 plies of the win was won (2,246 of 2,246), then 99.7% at 31 to 45
  plies, 98.9% at 47 to 69 and 93.1% at 71 or more.
- Positions that games reached: 1,193 of 1,195.
- Part of the gain over part 2 is a quieter machine, which let the search get about two plies deeper. Only the
  first point can be credited to the fixes.

The detail is part 3 of `docs/conversion-test.md`. The referee tables are now kept in `data/tables` (5.5 GB).

## A richer evaluation, tried and taken out (14 Dec, 16:05 IST)

The evaluation table was given numbers for where each piece stands relative to the two Masters. They predict
game results better and change nothing that could be measured:

- Against the Java engine at depth 6, 996 games each: 65.7% without them, 64.1% to 65.4% with them.
- Far endgame wins, both tables side by side on the same 795 positions: 761 won without them, 766 with them
  (chance 0.38).

So the code is out of the engine again and kept in `archive/2026-12-14-relative-numbers.tar.gz`. The detail is
the "Third round" section of `docs/evaluation-table.md`.

## The first move and the 1.5 s limit (14 Dec, 16:00 IST)

The engine used to make its 96 MB position table on the first move after it was set up. That either cut the
first search short (found on 12 Dec) or, after a first fix, made the first move take 1.5 to 2 s. It now makes
the table when it is set up, and the first move takes 1.40 s like every other, measured with one engine and
with eight at once. Part 4 of `docs/conversion-test.md` has the figures.

## Several search threads (15 Dec, 02:30 IST)

The engine can search with several threads and the web computer now uses 6. At the same 1.4 s it beat the one-thread
computer (ahead on 32 openings, behind on 6, of 150), scored 60.8% against the Java engine where one thread scored
57.8% on the same openings (that gap alone could be chance), and converted 776 of 795 far endgame wins to 772.
`docs/threads.md` has the test and what it does not cover. The Java engine is compiled again, in
`data/java-engine/classes`.
