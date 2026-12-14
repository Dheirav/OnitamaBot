# Conversion test: does the engine win the endgames it can win?

11 Dec 2026. The run started at 15:38 IST and finished at 19:40 IST.

Part 2, at the end of this document, is the same test one step outside the table: positions with 3 pieces a
side, played by the computer as it ships. It finished on 12 Dec 2026 at 01:17 IST.

Part 3 is part 2 run again on 14 Dec 2026, on the same positions, after the engine's clock fault and the
test's stopping rule were fixed. Its figures replace the recount in part 2.

Part 4, also 14 Dec 2026, plays the same positions with two evaluation tables side by side. It found no gain
from the new one, and it found that the clock fix of part 3 let a first move run past 1.5 s, which is fixed.

The goal for the computer is "never lose a winnable position". Matches against the Java engine cannot measure
that, because a match only says who won. This test measures it directly for the positions where the truth is
known: endgames with at most 5 pieces on the board, where the exact endgame table says who wins and in how many
plies.

## Short version

- **With the endgame table, as the web computer plays, nothing was lost.** On a third of the positions (1,251)
  it won every one, each in exactly the table's number of plies.
- **Without the table, the search won every position where the win was 29 plies away or nearer:** 2,612 of
  2,612 (95% range 99.85% to 100%).
- **Further away the search starts to fail:** 95.5% won at 31 to 45 plies, 74.1% at 47 to 69, and 28.8% at 71
  or more.
- **The nearest win it ever gave away was 29 plies off.** Of 25,861 moves made with the win 19 plies away or
  nearer, none gave the win away.
- **What this gives us:** a measured distance up to which the search can be trusted without help, which is
  about 29 plies in these small endgames. Positions with 6 or more pieces are outside the table and were not
  measured.

## What was tested

- **The player:** the computer as the web board runs it (1.4 s a move, the fitted evaluation, the position
  table, the capture search), but with the endgame table switched off and no thinking on the opponent's time.
  A new computer was started for every position, so nothing carried over.
- **The positions:** 3,753 positions where the table says the side to move wins in 3 plies or more. Wins in 1
  were left out because every engine finds them.
- **Two sources.** 2,436 were drawn at random from the table, up to 100 for each of seven bands of distance
  and each deal ("uniform"). 1,317 are the positions where self-play games first enter the table, from 600
  games a deal ("game"). The second source is nearer to real play, and the first reaches the far wins that
  games rarely show.
- **Four deals**, picked because their tables were built before and their longest wins differ:

  | Deal | Longest win in the table |
  |---|---|
  | Tiger, Ox, Crane, Monkey, Dragon | 56 plies |
  | Elephant, Mantis, Dragon, Monkey, Tiger | 73 plies |
  | Crab, Boar, Goose, Rooster, Crane | 118 plies |
  | Horse, Ox, Eel, Cobra, Elephant | 131 plies |

- **The play-out.** The computer plays the winning side. The other side defends from the table: it takes a
  draw by repetition when one move completes it, and otherwise the move that loses latest. After every move
  of the computer the table is asked again, so a move that gives the win away is caught on the spot.
- **Outcomes:** won, win thrown to a draw, win thrown to a loss, draw by threefold repetition, and "no
  progress" (the win no nearer after 30 of its moves in a row, which is this test's own stop rule).
- **Nothing was fixed beforehand about what counts as good enough.** This is a measurement, not a gate.

## The two controls

A test that never fails proves nothing, and a test that fails for its own reasons proves nothing either, so
both ends were checked.

- **The engine with the table** played a third of the positions (1,251, all four deals). It won all of them,
  each in exactly the table's number of plies, with 0 slower moves in 15,866. So the referee, the defender and
  the play-out agree with the table.
- **A random mover** on a 48 position trial won 0 of 48 and gave the win away on 48 of 74 moves. So the test
  does detect failure.

## Results

### By how far the win was at the start

All four deals and both sources together.

| Win in | Positions | Won | 95% range | Not won |
|---|---|---|---|---|
| 3 to 5 plies | 523 | 523 = 100% | 99.3% to 100% | |
| 7 to 11 | 702 | 702 = 100% | 99.5% to 100% | |
| 13 to 19 | 755 | 755 = 100% | 99.5% to 100% | |
| 21 to 29 | 632 | 632 = 100% | 99.4% to 100% | |
| 31 to 45 | 595 | 568 = 95.5% | 93.5% to 96.9% | 17 thrown to a loss, 8 to a draw, 2 repetitions |
| 47 to 69 | 324 | 240 = 74.1% | 69.0% to 78.5% | 49 thrown to a loss, 17 to a draw, 16 repetitions, 2 no progress |
| 71 or more | 222 | 64 = 28.8% | 23.3% to 35.1% | 101 thrown to a loss, 22 to a draw, 35 repetitions |

The share over all 3,753 positions (92.8%) is not a rate of anything. The bands were filled evenly on
purpose, while far wins are rare in play, so only the share inside a band means something.

The positions that games actually reached give the nearest thing to a rate in play:

| Deal | Game positions | Won |
|---|---|---|
| Tiger, Ox, Crane, Monkey, Dragon | 212 | 212 = 100% |
| Elephant, Mantis, Dragon, Monkey, Tiger | 208 | 208 = 100% |
| Crab, Boar, Goose, Rooster, Crane | 464 | 454 = 97.8% |
| Horse, Ox, Eel, Cobra, Elephant | 433 | 405 = 93.5% |

On the two ordinary deals the games almost never enter the table with a win further than 29 plies off (5 of
420 positions), which is why nothing fails there. On the two deals with long wins they often do.

### Move by move

A play-out that starts far away passes through every nearer distance on its way, so the moves say more than
the starts. This is every move the computer made, 42,521 in all, by how far the win was when it moved.

| Win was | Moves | Gave the win away | Made the win slower | Its search had proved the win |
|---|---|---|---|---|
| 1 ply | 3,484 | 0 | 0 | 100% |
| 3 to 5 | 6,634 | 0 | 0 | 100% |
| 7 to 11 | 8,103 | 0 | 1 | 100% |
| 13 to 19 | 7,640 | 0 | 39 = 0.5% | 94.5% |
| 21 to 29 | 6,399 | 3 = 0.05% | 336 = 5.3% | 26.0% |
| 31 to 45 | 5,709 | 24 = 0.42% | 500 = 8.8% | 0.0% (1 move) |
| 47 to 69 | 3,504 | 114 = 3.3% | 289 = 8.3% | 0% |
| 71 or more | 1,048 | 73 = 7.0% | 45 = 4.3% | 0% |

This shows three zones.

- **Up to 19 plies the search proves the win** and plays it out. No move there gave anything away.
- **From 21 to 29 plies it usually has not proved the win** (26% of moves), but it still picks a winning move
  almost every time. The three slips were all at 29 plies, in play-outs that started further away.
- **Past about 30 plies it never proves the win**, and the evaluation decides the move. The risk for each
  move then grows with the distance.

### What the failures look like

269 positions were not won: 167 thrown to a loss, 47 thrown to a draw, 53 drawn by repetition and 2 stopped
for no progress.

- **The search did not know.** At all 214 moves that threw a win, its search reported an open position, at a
  mean depth of 16.9.
- **The evaluation pointed the wrong way.** At 141 of those 214 moves it rated its own position as better
  than level, and at 71 as worse. So its number is no warning.
- **Mostly two pieces a side.** 198 of the 214 losing moves were made with a Master and one Student on each
  side. I did not record the board at the other moves, so I cannot say that this ending is harder for each
  move, only that this is where the wins were lost.
- **A thrown win is not a quick loss.** When a win became a loss, the opponent's win was 19 to 99 plies away,
  with a median of 49. Against the perfect defender that is lost. Against anything weaker it is still a game.
- **Repetitions.** 53 wins became draws by threefold repetition. All started 37 plies or more from the win.
  The table knows nothing of repetition, so a detour that still "wins" in the table can walk into a third
  occurrence.
- **Won, but not by the shortest way.** Of the 3,484 wins, 2,973 took exactly the table's number of plies.
  The other 511 took 8.5 plies more on average, and the longest detour was 66 plies.

### The clock

- **Held.** No move went past 1.45 s, and the longest was 1.43 s. The mean was 0.57 s.
- **Open positions.** On the 15,412 moves where the search saw no forced result it used 1.40 s and reached a
  mean depth of 17.9. In the clock match against the Java engine the mean depth on open positions was 14.2,
  so the search goes about four plies deeper here because few pieces mean few moves.

## What it means

1. **Inside the table the goal is met, and it is the table that meets it.** With the table the computer won
   every position in the shortest way. Without it, it loses a real share of the far wins. So the table is not
   a small extra for the endgame: it is what covers the wins the search cannot see.
2. **The search alone is reliable to about 29 plies in these endgames.** That is further than it can prove
   (about 19), because between 21 and 29 plies it finds the right move without having proved anything.
3. **The evaluation does not know how to win a long endgame.** Past the search's reach it throws 3% to 7% of
   the wins on each move, and it thinks it is ahead while doing so. It was fitted on game results of ordinary
   self-play, where such positions are rare.
4. **Outside the table this is not measured, and I expect it to be worse.** This is my inference. With 6 or
   more pieces there are more moves, the search is about four plies shallower, and no table helps. A win
   there that is further off than the search can see depends on the evaluation in the same way as the far
   wins here.

## Limits

- **Endgames only**, with at most 5 pieces. Openings and middle games are untouched by this test.
- **Four deals of 4,368**, two of them chosen because they have long wins.
- **Random positions may be ones no game reaches.** The game positions are nearer to play, but they come from
  self-play at 30,000 positions a move.
- **The defender is perfect.** Any real opponent defends worse, so results in play would be better than these.
- **The clock decides the depth**, and the machine was shared: four test processes and another job, at a load
  of about 3.5. On an idle machine each move would search somewhat more.
- **No thinking on the opponent's time**, which was worth about 0.9 plies in the earlier measurement.
- **One run.** The positions are fixed by a seed, but the clock makes the moves depend on the machine, so a
  second run would differ in detail.
- **Only winning positions.** Holding a drawn position and setting traps in a lost one were not tested. There
  are also very few drawn positions in these tables (0.00% to 0.03% of random ones).
- **No unit tests for the tool.** The two controls are its check.
- **No engine code changed today after the 12:24 IST build**, so the Rust and Python suites were not run again.

## Files, and how to run it again

- `tools/convert_test.py`: the test. `tables` builds the tables, `make` draws the positions, `run` plays them
  out, `report` prints the tables above. `report --failures FILE` writes every position that was not won.
- `tools/convert-progress.sh DIR`: the read-only progress reader.
- `docs/convert-run1/run.sh`: the exact commands of this run.
- `docs/convert-run1/report.txt`: the full report, by deal, source and band.
- `docs/convert-run1/failures.jsonl`: the 269 positions that were not won, each at the move where it went
  wrong, with the table's move. This is the set to try a search or evaluation change on.
- `docs/convert-run1/control/report.txt`: the control with the table.
- `docs/convert-run1/positions.jsonl` and `results-*.jsonl`: the positions and every move played.
- The four tables (0.21 GB each) were in the session's scratchpad, which is no longer available.
  `convert_test.py tables` builds one again in about 40 seconds.

The whole run took 4 hours on four processes. The long-win deals take most of it, because a far win needs
many moves at 1.4 s each.

# Part 2: one step outside the table

12 Dec 2026. The tables were built on 11 Dec from 20:38 IST, and the play-outs ran from 00:21 to 01:17 IST on
12 Dec.

Part 1 measured the bare search in positions that the web computer's own table covers anyway. What matters for
the real computer is the first kind of position it has no table for, which is 3 pieces a side. Its own table
(at most 5 pieces in all) is one capture away there, so the search can see into it, but the first moves have to
come from the search itself.

## Short version

- **Up to 29 plies from the win, nothing was given away.** With 6 pieces on the board and the engine already
  running, 0 of 2,899 moves gave the win away (95% range 0 to 0.13%). That is the same line as in part 1.
- **Further away it still gives wins away:** 0.22% of its moves at 31 to 45 plies, 0.63% at 47 to 69, and 4.17%
  at 71 or more.
- **By position, 3,656 of 3,734 were won.** That figure is not a rate, because the bands of distance were filled
  evenly on purpose. By band it is 99.1% at 31 to 45 plies, 95.5% at 47 to 69 and 84.6% at 71 or more.
- **Positions that games reached: 1,189 of 1,195 won.** On the two ordinary deals it was 356 of 356.
- **Inside its own table it made no mistake.** After a capture it played 49,236 moves from the table. None gave
  a win away and none took a slower win.
- **The test has two flaws, which I found while reading it.** They account for 23 of the 78 positions that were
  not won, including every one where the win started 29 plies away or nearer. Both are described below.
- **It found a fault in the engine:** the engine starts its clock before it sets up its position table, so the
  first move after the engine starts can be searched far too shallowly on a busy machine.

## What was tested

- **Deals:** the same four as part 1.
- **Positions:** exactly 3 pieces a side, which the whole 3-a-side table calls won for the side to move. Up to
  100 were drawn at random for each of the seven bands of distance, and the rest are the positions where 600
  games the engine played against itself first had 3 pieces a side. That gave 3,734 positions (Horse deal
  1,103, Tiger deal 715, Crab deal 1,136, Elephant deal 780).
- **The player:** the computer as it plays on the web board, with its own table (3 a side, at most 5 pieces in
  all), its position table and 1.4 s a move. It did not think on the opponent's time, because the defender
  answers at once.
- **The defender:** perfect play from the whole table, as in part 1.
- **The referee:** the whole 3-a-side table of the deal, 1,075,280,850 positions in 1.17 GB.

## The checks

- **The four referee tables:** each was checked forward after it was built, with 0 mismatches in 1,075,280,850
  positions. The longest forced results are 141 plies (Horse deal), 78 (Tiger), 124 (Crab) and 110 (Elephant).
- **The control:** a third of the positions (1,245) were played with the referee's table given to the engine.
  It won 1,245 of 1,245, each in exactly the table's number of plies, with no slower move in 17,994.
- **The logs:** no errors, and no rule disagreement.

## Results

### By how far the win was at the start

The second column leaves out the 66 play-outs whose first move was cut short (the first flaw below).

| Win was this far off | Won, all positions | Won, without those 66 |
|---|---|---|
| 3 to 5 plies | 433 of 433 = 100% | 433 of 433 = 100% |
| 7 to 11 | 518 of 519 = 99.8% | 512 of 513 = 99.8% |
| 13 to 19 | 641 of 645 = 99.4% | 636 of 637 = 99.8% |
| 21 to 29 | 646 of 649 = 99.5% | 637 of 638 = 99.8% |
| 31 to 45 | 687 of 693 = 99.1% | 677 of 680 = 99.6% |
| 47 to 69 | 511 of 535 = 95.5% | 497 of 513 = 96.9% (95% range 95.0 to 98.1) |
| 71 or more | 220 of 260 = 84.6% | 219 of 254 = 86.2% (95% range 81.4 to 89.9) |

In the second column the three positions not won at 29 plies or nearer are all play-outs that the test's
30-move rule stopped while they were being won (the second flaw below). So no win that started 29 plies away
or nearer was lost by a move of a running engine.

The outcomes of the 78 positions not won: 51 turned into a loss, 22 into a draw, 1 was drawn by repetition,
and 4 were stopped by the 30-move rule.

### Positions that games reached

| Deal | Won |
|---|---|
| Tiger, Ox, Crane, Monkey, Dragon | 183 of 183 |
| Elephant, Mantis, Dragon, Monkey, Tiger | 173 of 173 |
| Horse, Ox, Eel, Cobra, Elephant | 402 of 403 |
| Crab, Boar, Goose, Rooster, Crane | 431 of 436 |

Of the 6 not won, 2 had their first move cut short and 1 was stopped by the 30-move rule. The other 3 were
real: wins that started 59, 75 and 75 plies away on the Crab deal.

### Move by move

Only the moves made with 6 pieces on the board count here, and only the later moves of a play-out, where the
engine was already running. There are 6,086 of them.

| The win was this far off | Moves | Gave the win away | Its search had proved the win |
|---|---|---|---|
| 1 ply | 295 | 0 | 100% |
| 3 to 5 | 202 | 0 | 100% |
| 7 to 11 | 312 | 0 | 100% |
| 13 to 19 | 861 | 0 | 100% |
| 21 to 29 | 1,229 | 0 | 95.6% |
| 31 to 45 | 1,361 | 3 = 0.22% | 70.9% |
| 47 to 69 | 1,275 | 8 = 0.63% | 60.2% |
| 71 or more | 551 | 23 = 4.17% | 43.4% |

- **Every move that gave a win away was made with 6 pieces on the board,** and the search's own verdict was
  "open" each time. It never called a position won and then gave it away.
- **The nearest win given away by a running engine was 41 plies off.**
- **When a win turned into a loss, the loss was 7 to 109 plies away** (median 51), so these are not blunders
  that a short search would see.
- **Depth:** where its search saw no forced result, a running engine reached 16.0 plies on average in 1.41 s.
  It was 13.6 and 14.0 on the two deals with long wins, and 18.5 and 19.1 on the other two.

## The two flaws in the test

**1. The first move of every play-out was made by an engine that had just been started.** The test starts a
new engine for each position. The engine starts its 1.4 s clock when it is told to search and only then sets
up its position table, which is 96 MB. On an idle machine that costs little. Here five engines ran at once
and something else loaded the machine as well, so setting the table up sometimes used most of the clock.

- 66 first moves with an open result were searched 6 plies deep or less, and they took 2.38 s on average. Later
  moves reach 12 plies or more in 95% of cases.
- 19 of the 73 wins given away happened on those 66 moves, which is 28.8% of them. They include all 5 wins
  given away that started 29 plies away or nearer (17, 17, 19, 21 and 23 plies).
- The web computer keeps its engine running for the whole session, so this hits it on the first move after the
  server starts and not once a position. The test makes it look far more common than it is.

**2. The 30-move rule stops play-outs that are being won.** The rule ends a play-out after 30 of the
computer's moves that got no nearer to the win than it had been before. With its own table the computer
sometimes swaps a near win for a far one that is certain. In one case the win was 21 plies off, and its move
captured into a table position that is won in 65. It then walked that win down 2 plies a move, without one
slip, and the rule stopped it 11 plies from the end. All 4 "no progress" play-outs are of this kind. They were
not played to the end, but each was inside its own table by then, and in this run none of the 49,236 moves
played from that table gave a win away or was slower. So I count them as wins that the test cut off, which is
my inference and not something that was played out.

## What else it showed

- **It takes slow wins.** When its search found a forced win, 1,000 of its moves took a win that was slower
  than the best one, by 10 plies on average and by 74 at most. The search stops at the first forced win it
  finds, and a capture into its table is a forced win of whatever length the table says. This costs no wins,
  but it makes games longer than they need to be. Of the 3,656 positions won, 2,664 were won in the table's
  own number of plies, and the longest detour was 56 plies.
- **Compared with part 1, far wins are given away less often per move:** 0.22%, 0.63% and 4.17% in the three
  far bands here, against 0.42%, 3.3% and 7.0% there. The positions and the number of pieces differ, so this
  is a loose comparison. The likely reason is the table one capture away: at 47 to 69 plies its search had
  proved the win on 60.2% of moves here and on almost none there. No arm of this test ran the bare search on
  the same positions, so the table's share of the gain is not measured.

## What it means

- **The 29-ply line holds one step outside the table.** Up to there the shipped computer does not give a
  winnable 3-a-side position away, as far as 2,899 moves can show.
- **Far wins are still at risk.** Beyond about 45 plies a real share is lost against perfect defence: 3% of
  positions at 47 to 69 plies and 14% at 71 or more. A real opponent defends worse than the table does, so
  games would look better than this.
- **Positions with 7 or more pieces are still not measured.** There is no table to referee them.

## Limits

- **Four deals** of 4,368, two of them picked for their long wins.
- **A perfect defender,** and only winning positions. Holding a draw and setting traps were not tested.
- **Random positions** may not be reachable in a game. The positions that games reached are counted apart.
- **The recount is after the fact.** "Without the 66" uses a line (6 plies) that I drew after seeing the data.
  A clean figure needs a second run with the engine warmed up before the clock starts.
- **The machine was shared.** The load was about 5 from the five engines. It rose to between 8 and 14 for
  five minutes (00:37 to 00:41 IST) during the Horse deal, because of something else that I did not
  identify, and free memory fell to 1.8 GB for two minutes near the end. `load.log` has it.
- **The first start hung.** A bug in my launcher stopped the run at 21:23 IST on 11 Dec before any position
  was played, and it was restarted at 00:21 IST. `run.sh` says what was wrong.
- **No engine code changed,** so the Rust and Python suites were not run again.

## Files

- `docs/convert-run2/report.txt`: the full report by deal, source and band.
- `docs/convert-run2/breakdown.py` and `breakdown.txt`: the recount that separates the first moves from the
  later ones, and the 30-move rule's stops. Every number in this part that is not in `report.txt` is there.
- `docs/convert-run2/failures.jsonl`: the 78 positions not won, each at the move where it went wrong.
- `docs/convert-run2/control/report.txt` and `control/check-NAME.txt`: the control.
- `docs/convert-run2/tables.sh` and `run.sh`: the exact commands. `load.log`: the machine's load each minute
  (the lines after its "restart" line belong to the run).
- The referee tables (1.17 GB each) were in the session's scratchpad, which is no longer available. Building
  the four again takes about 25 to 40 minutes.

The play-outs took 56 minutes with five at a time. That is much quicker than part 1, because most moves come
straight from the computer's own table.

# Part 3: the same test after the two fixes

14 Dec 2026. The tables were built from 13:51 IST and the play-outs ran from 14:18 to 14:35 IST.

Part 2 ended with two flaws in the test and a fault in the engine, and its clean figures were a recount made
after the fact. This part plays the same 3,734 positions again, in the same way, with both fixed:

- **The engine** now sets up its position table first and starts the 1.4 s clock after that
  (`search::ready_then_deadline`, used by `go` and `ponder`).
- **The stopping rule** now counts its 30 moves from the last time the win got nearer or moved away, so a
  play-out that swaps a near win for a far but certain one is given the time to walk it down.

The test still starts a new engine for every position, as in part 2. That is on purpose: the first move of
each play-out is then the case the clock fault hit, so the run checks the engine fix as well.

## Short version

- **No first move was cut short.** In part 2, 66 first moves were searched 6 plies deep or less. Here none
  was, and the shallowest 5% of first moves still reached 13 plies.
- **Up to 29 plies from the win, every position was won:** 2,246 of 2,246. Move by move, with the engine
  already running, 0 of 2,929 moves gave a win away (95% range 0 to 0.13%).
- **Far wins are still given away, less often than in part 2:** 99.7% of positions won at 31 to 45 plies,
  98.9% at 47 to 69 and 93.1% at 71 or more, where part 2 had 99.1%, 95.5% and 84.6%.
- **Overall 3,708 of 3,734 were won** (not a rate, because the bands are filled evenly). The 26 others were
  given away: 16 to a loss and 10 to a draw. No play-out ended by repetition or by the stopping rule.
- **Positions that games reached: 1,193 of 1,195 won.** The two lost were wins in 75 and 81 plies.
- **Part of the gain over part 2 is the machine and not the code.** It was quieter this time, and the search
  got about two plies deeper on every move. Only the first two points above can be credited to the fixes.

## The checks

- **Tables:** eight this time, the capped one and the whole one for each deal. All eight agreed with the
  forward check, with 0 mismatches (`make.log`).
- **Control:** the engine with the referee's table won 1,245 of 1,245 positions, each in exactly the table's
  number of plies.
- **Errors:** none in any log, and no failure marker was written.
- **Engine:** the build of 13:48 IST with the clock fix, frozen in `docs/convert-run3/bin/`. Both suites
  passed on that code (94 Rust tests, 155 Python).

## Results

### By how far the win was at the start

| Win was this far away | Part 2 | Part 3 |
|---|---|---|
| 3 to 5 plies | 433 of 433 | 433 of 433 |
| 7 to 11 | 518 of 519 | 519 of 519 |
| 13 to 19 | 641 of 645 | 645 of 645 |
| 21 to 29 | 646 of 649 | 649 of 649 |
| 31 to 45 | 687 of 693 = 99.1% | 691 of 693 = 99.7% (95% range 99.0 to 99.9) |
| 47 to 69 | 511 of 535 = 95.5% | 529 of 535 = 98.9% (95% range 97.6 to 99.5) |
| 71 or more | 220 of 260 = 84.6% | 242 of 260 = 93.1% (95% range 89.3 to 95.6) |

By deal, the positions that games reached: 434 of 436 on Crab, Boar, Goose, Rooster, Crane, and all of them on
the other three (173, 403 and 183).

### Move by move

The computer made 60,535 moves. 50,533 of them came from its own table, with 5 pieces or fewer on the board:
none gave a win away and none was slower than the table's best. The other 10,002 were made with 6 pieces.

Later moves of a play-out, with 6 pieces, by how far the win was when it moved:

| Distance | Moves | Gave the win away | Part 2 |
|---|---|---|---|
| 29 plies or nearer | 2,929 | 0 | 0 of 2,899 |
| 31 to 45 | 1,408 | 0 | 3 = 0.22% |
| 47 to 69 | 1,348 | 4 = 0.30% | 8 = 0.63% |
| 71 or more | 583 | 13 = 2.23% | 23 = 4.17% |

All 26 moves that gave a win away were made with 6 pieces and with the search calling the position open. 9
were first moves of a play-out, the nearest of them 35 plies from the win, and 17 were later moves, the
nearest 53 plies from the win.

### The two fixes

**The clock.** The first moves are where a new engine meets the clock, so they show the fix:

| First moves where the search saw no forced result | Part 2 | Part 3 |
|---|---|---|
| How many | 769 | 583 |
| Mean depth | 13.1 | 16.3 |
| Depth of the shallowest 5% | 3 | 13 |
| Searched 6 plies or less | 66 | 0 |
| Took more than 1.6 s | 52 | 5 |
| Gave the win away | 39 = 5.07% | 9 = 1.54% |

Of the 66 positions whose first move was cut short in part 2, 45 were won both times and the other 21 were
won here. None was lost here.

**The stopping rule.** It stopped no play-out. The four that the old rule stopped in part 2 (ids 2482, 2544,
648 and 734) were all played to a win here, in 79, 69, 101 and 95 plies. Part 2 counted them as wins by
inference, and that inference held. The longest play-out of the run was 121 plies.

### The same positions, both runs

| | Positions | Won both times | Only in part 2 | Only here | Neither |
|---|---|---|---|---|---|
| All | 3,734 | 3,649 | 7 | 59 | 19 |
| First move cut short in part 2 | 66 | 45 | 0 | 21 | 0 |
| The others | 3,668 | 3,604 | 7 | 38 | 19 |

Among "the others", 4 of the 38 are the play-outs the old rule stopped. That leaves 34 against 7, and the
fixes do not explain it, because for those positions the engine's code is the same in both runs. What differs
is the machine. In part 2 it was shared with another job, and here it carried little beside the five engines,
so the search got deeper in the same 1.4 s:

| Deal | Mean depth of open moves, part 2 | Part 3 |
|---|---|---|
| Crab, Boar, Goose, Rooster, Crane | 13.6 | 15.6 |
| Elephant, Mantis, Dragon, Monkey, Tiger | 19.1 | 20.7 |
| Horse, Ox, Eel, Cobra, Elephant | 14.0 | 16.2 |
| Tiger, Ox, Crane, Monkey, Dragon | 18.5 | 20.8 |

So about two plies more went with roughly half as many far wins given away per move (0.30% against 0.63% at
47 to 69 plies, 2.23% against 4.17% at 71 or more). That is two runs on different days and not an experiment
with depth as the only difference, so it is my reading of them. It does say that how far wins fare depends on
how much time the machine really gives the search.

## What else it showed

- **It still takes slow wins:** 1,158 of the 10,002 moves with 6 pieces kept the win but took a slower one,
  by 10.0 plies on average and by 74 at most. Of the 3,708 positions won, 2,710 were won in the table's own
  number of plies. Nothing about this was changed.

## What it means

- **The 29-ply line now rests on a clean run.** Every position that started within 29 plies of the win was
  won, where part 2 needed a recount to say so.
- **The engine fault is gone where the test can see it.** The web computer paid it on the first move after
  the server started and on the first move after each new deal's table was loaded, so this was worth more
  than part 2 said.
- **Far wins are still at risk:** 1.1% of positions at 47 to 69 plies and 6.9% at 71 or more were lost against
  perfect defence, on a quiet machine. On a busy one, part 2's figures are the ones to expect.
- **Positions with 7 or more pieces are still not measured.**

## Limits

- **The same positions as part 2,** so this is not a fresh sample. Nothing was tuned on them between the
  runs: the engine's only change is the order of two steps in `go`.
- **Four deals** of 4,368, a perfect defender, and only winning positions.
- **The two runs differ in machine load,** so the difference between them does not measure the fixes, apart
  from the count of first moves cut short and the four play-outs the old rule stopped.
- **One disturbance of my own.** A fit for the evaluation work ran beside the first deal's play-outs for
  about 20 seconds at the start (14:18:42 to at most 14:19:07 IST), until I stopped it by hand. It can have
  touched at most the first 111 positions of the Horse deal. None of those was lost. `load.log` has the
  one-minute load at 7.8 and 7.7 for the first two minutes of the play-outs, 6.3 in the third, and between
  3.8 and 5.6 for the rest.
- **A new engine for every position** means each first move starts with an empty position table. In a game
  the table holds the search of the moves before, so real first moves into these positions are better placed.
- **No thinking on the opponent's time,** as in parts 1 and 2.

## Files

- `docs/convert-run3/report.txt`: the full report by deal, source and band.
- `docs/convert-run3/breakdown.txt`: the first moves apart from the later ones, and the comparison with part 2
  position by position. It is made by `tools/convert_breakdown.py DIR --against docs/convert-run2`, which
  replaces the one-off `breakdown.py` of part 2 and gives the same numbers on part 2's data.
- `docs/convert-run3/failures.jsonl`: the 26 positions not won, each at the move where it went wrong.
- `docs/convert-run3/control/`, `make.log`, `load.log`, `run.sh`, and `bin/` with the two binaries the run used.
- `data/tables/`: the eight tables, 5.5 GB. They are in the project now and not in the scratchpad, so the test
  can be run again without the 26 minutes it took to build them.
- `tests/test_convert_rule.py`: the stopping rule's tests.

The play-outs took 17 minutes with five at a time, against 56 in part 2. The moves themselves took 53 minutes
of engine time against 76, because deeper searches prove wins sooner, and the time outside the moves fell from
1.16 s a position to 0.28 s. Both are the quieter machine.

# Part 4: two evaluation tables side by side, and what the clock fix cost

14 Dec 2026. The control ran at 15:05 IST and the play-outs from 15:06 to 15:48 IST.

A new form of evaluation table was fitted on 14 Dec (`docs/evaluation-table.md`, third round). It did not beat
the built-in table in matches against the Java engine, but it was proposed for far endgame wins, which a match
score does not measure. So this run plays the 3,734 positions of parts 2 and 3 twice:

- **`base`:** the computer as it ships, with the built-in table.
- **`rel`:** the same with the new table (`docs/pst-run5/full-looser.txt`).

The two arms ran at the same time, three play-outs each, so whatever the machine was doing hit both alike.
Part 3 showed how much the load matters, so part 3's figures are not the baseline here. `base` is.

## Short version

- **The new table is not shown to win more far endgames.** On the 795 positions whose win was 47 plies or more
  away, `base` won 761 and `rel` 766. 8 were won only by `base` and 13 only by `rel`, a split that chance gives
  more than one time in three (0.38). The test, fixed before the run, asked for a chance below 0.05.
- **Up to 29 plies both won everything again:** 2,246 of 2,246 each.
- **The clock fix of part 3 had a cost that part 3 did not see.** The first move after the engine is set up
  now took 1.61 s on average, and 258 of `base`'s 666 open first moves took more than 1.6 s. The limit for a
  move is 1.5 s. This is fixed in the engine now (below), and the fix is measured.

## The checks

- **Control:** one position in ten, 374 positions, all won in exactly the table's number of plies.
- **Errors:** none in any log.
- **Both arms played all 3,734 positions,** with the binaries frozen in `docs/convert-run4/bin/`.

## Results

| Win was this far away | `base` | `rel` |
|---|---|---|
| 29 plies or nearer | 2,246 of 2,246 | 2,246 of 2,246 |
| 31 to 45 | 692 of 693 | 691 of 693 |
| 47 to 69 | 528 of 535 = 98.7% | 527 of 535 = 98.5% |
| 71 or more | 233 of 260 = 89.6% | 239 of 260 = 91.9% |
| All | 3,699 of 3,734 | 3,703 of 3,734 |
| Positions that games reached | 1,194 of 1,195 | 1,195 of 1,195 |

Position by position: 3,690 won by both, 9 only by `base`, 13 only by `rel`, 22 by neither (chance 0.52).

Later moves with 6 pieces that gave the win away:

| Distance | `base` | `rel` |
|---|---|---|
| 29 plies or nearer | 0 of 2,937 | 0 of 2,928 |
| 31 to 45 | 1 of 1,396 | 2 of 1,413 |
| 47 to 69 | 6 of 1,324 = 0.45% | 8 of 1,329 = 0.60% |
| 71 or more | 18 of 591 = 3.05% | 12 of 644 = 1.86% |

Open moves on a running engine reached a mean depth of 16.8 for `base` and 16.7 for `rel`, so the longer
scoring of the new table cost about a tenth of a ply at the clock.

`base` here is the same engine as in part 3 and won 3,699 where part 3 won 3,708, with a mean depth of 16.8
against 18.0. Six play-outs at a time load the machine more than five do. That is the same lesson as part 3:
the far wins depend on how much time the machine really gives.

## The first move ran past the limit, and the fix

Part 3 fixed the clock fault by making the 96 MB position table first and starting the 1.4 s clock after it.
That gave the search its full time, but the time to make the table was then added to the move. The test
records how long each `go` takes:

| First moves where the search saw no forced result | Part 3 (five at a time) | Part 4, `base` (six at a time) |
|---|---|---|
| Mean time | 1.45 s | 1.61 s |
| Took more than 1.6 s | 5 of 583 | 258 of 666 |

So on a loaded machine the first move after a setup took well over the 1.5 s a move may take. Part 3 had the
figures (1.45 s on average) and I did not read them as a problem then.

**The fix:** the engine now makes the table when it is set up, which is when the weights, the evaluation
table or the endgame table are set (`fresh_kept` in `rust/src/main.rs`), and not when it is first asked to
move. The wait falls where nobody is waiting for a move.

Measured on this machine, the first and the second move of a new engine, 1.4 s clock:

| | First move | Second move |
|---|---|---|
| Part 3's fix, one engine alone | 1.53 s | 1.40 s |
| Part 3's fix, eight engines at once | 1.84 s (longest 1.99) | 1.40 s |
| Now, one engine alone | 1.41 s | 1.41 s |
| Now, eight engines at once | 1.40 s (longest 1.41) | 1.40 s |

- **Tests:** two new ones in the engine binary. Every command that sets the engine up must leave the table
  ready, and a change of setup must give an empty table and not keep the old one's scores.
- **Deliberate breaks:** nine, one at each place the table is made or replaced. The tests caught all nine.
- **Same play:** with the table kept or not, the engine searched 55 positions exactly as part 3's build did.
- **Not done:** the conversion test was not run again with this build. The searches are the same, so I expect
  part 3's figures with first moves at 1.4 s, but that is an expectation.

The web server was down the whole time, so nobody played a game with part 3's fix in it.

## Limits

- **One new table,** chosen beforehand by its fit. The four others of that round were not tried here.
- **The same positions for the fourth time.** Nothing was tuned on them, and the comparison is between two
  arms of one run, but they are four deals and not a fresh sample.
- **A perfect defender, only winning positions, no thinking on the opponent's time,** as in every part.
- **Six play-outs at a time** is a heavier load than the computer has in a real game.

## Files

- `docs/convert-run4/far.txt`: the judged comparison. `run.sh` has the rule as it was written before the run.
- `docs/convert-run4/base/` and `rel/`: `report.txt`, `breakdown.txt` and `failures.jsonl` for each arm.
  `rel/breakdown.txt` ends with the position-by-position comparison.
- `docs/convert-run4/control/check.txt`, `load.log`, and `bin/` with the binaries both arms used.

The play-outs took 42 minutes for the two arms. The estimate while it ran said 24, because it was calibrated
on five play-outs at a time on a quieter machine.

