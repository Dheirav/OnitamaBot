# The fitted evaluation table (10 Dec 2026)

This is step 3 of the plan in `docs/ENGINE-AUDIT.md`. The audit found that the hand-made evaluation was the weakest
part of the engine: with both engines held to the same depth, ours scored 32 to 34% against Bennedich's Java engine.
The search rebuild did not change that, because it changed how fast the engine looks and not how well it judges.
This step replaces the judgement itself.

## The short version

- The evaluation is now a table of 948 fitted numbers, where it used to be five weights picked by hand.
- The numbers were fitted from 100,000 games the engine played against itself, by finding the table that best
  predicts which side went on to win.
- Against the Java engine at 1.4 s a move, over two sets of 100 openings (400 games), the engine with the table
  scored **46.4%**, where the same engine with the hand-made weights scored 34.4%. Game for game, 77 results got
  better and 29 got worse. So the table is worth about 12 points, and the engine is closer to the Java engine but
  still behind it.
- The two sets disagree on the size: 50.0% against 33.5% on the first openings, and 42.8% against 35.2% on fresh
  ones. The table was the best of five on the first openings, which flatters it there, so the fresh openings are
  the fairer of the two.
- The web computer plays with the table since 20:40 IST on 10 Dec 2026.
- **Second round (23:35 IST):** a table fitted on twice the games, with a tenth of the pull on the per-card
  numbers, scored 50.1% against the Java engine with both held to depth 10, where the first table scored 46.9%
  on the same 497 openings (150 results better, 116 worse). It is the built-in table since 23:33 IST. The gain is
  about 2 to 3 points and was not measured at the clock. See "Second round of fitting" at the end.

## What the table is

From the side to move, a position scores "mine minus theirs" of three things, plus a constant for having the move:

1. **A score for each piece by its kind and its square.** A Student and a Master have a table each, 25 squares, read
   from the owner's seat.
2. **An extra score for each piece for each of the two cards its owner holds.** A piece's worth on a square depends on
   where its owner's cards can take it, and one number per square cannot say that. The largest of these numbers
   belong to Tiger, for a piece on the middle file.
3. **The three terms the hand-made evaluation had:** a card in hand could take the Master, the number of legal
   moves, and the number of squares the Master could step to in safety.

Every number has two versions, one for a board with all eight Students and one for a board with none. A position
uses the mix that matches the Students left. This matters most for the Master: on a full board the table wants it
near home. On a bare board it is worth about 200 points on the far two ranks and about minus 140 on its own back
rank, because the game turns into a race for the Temple Arch.

The game is the same in a mirror, left to right, when the cards are mirrored too (Frog and Rabbit, Goose and
Rooster, Horse and Ox, Eel and Cobra swap, and the other eight cards are their own mirror image). The fit treats a
number and its mirror twin as one parameter. That leaves 474 parameters with two versions each, so 948 numbers.

The code is `rust/src/pst.rs`. The table the engine is built with is `rust/data/pst.txt`, and
`rust/target/release/tune show rust/data/pst.txt` prints it as boards.

## How it was fitted

**The games.** `tune games` played the engine against itself 100,000 times (`data/selfplay-1`, 251 MB, 20 minutes on
6 threads, seed 20261210). Each game starts from a random deal and 2 to 8 random moves, so that games differ and so
that some start with one side already ahead. Without lopsided games the fit cannot learn what a piece is worth.
After the random moves both sides search 20,000 positions a move with the hand-made evaluation. Red won 49.9%, blue
49.8% and 0.4% were draws. That gave 3,271,135 positions, each stored with the result its game ended in.

**The fit.** `tune fit` is a logistic regression: the chance that the side to move wins is the logistic curve of
the position's score, and the fit lowers the average surprise at the actual results (the log loss). The loss has a
single lowest point, so the answer does not depend on where the fit starts. The per-card numbers are pulled toward
zero, so that a card and square seen only a few times does not get a wild number. Every tenth game is left out of
the fit and used only to measure it.

This is the standard way of tuning a chess evaluation from game results. The numbers come from our own engine's
games and from nothing else. No score, table or code of the Java engine went into them.

**How well it predicts.** Loss on the games left out, where lower is better and 0.6931 is a coin toss:

| Table | Fitted on | Loss | Hand-made evaluation on the same positions |
|---|---|---|---|
| `base` | squares only, no per-card numbers | 0.5951 | 0.6322 |
| `cards` | with the per-card numbers | 0.5910 | 0.6322 |
| `cards-loose` | weaker pull on the per-card numbers | 0.5898 | 0.6322 |
| `cards-quiet` | only positions where the side to move cannot capture | 0.5680 | 0.6067 |
| `cards-forced` | also positions where the search already saw a forced result | 0.5078 | 0.5901 |

The rows are not comparable with each other where the positions differ (the last two). Each row is comparable with
the hand-made evaluation next to it, and the table wins every time. Predicting results is not the same as playing
well, so the matches below are what decides.

## Matches against the Java engine

All matches are 100 openings, each played with both colours, so 200 games. One match has about 3.5 points of noise.
There were no rule disagreements or errors in any of them.

**Both engines to depth 6, the openings of the earlier baselines (seed 770000), `docs/pst-run1`:**

| Evaluation | Wins, losses, draws | Score |
|---|---|---|
| Hand-made (`docs/vs-java-run3/d6`) | 62, 135, 3 | 31.8% |
| `base` | 82, 116, 2 | 41.5% |
| `cards` | 95, 103, 2 | 48.0% |
| `cards-loose` | 88, 112, 0 | 44.0% |
| `cards-quiet` | 83, 117, 0 | 41.5% |
| `cards-forced` | 98, 100, 2 | 49.5% |

**Both engines to depth 6, fresh openings (seed 880000), `docs/pst-run2/fresh`.** Five tables were tried above, and
the best of five looks better than it is. These openings were used to choose nothing.

| Evaluation | Wins, losses, draws | Score |
|---|---|---|
| Hand-made | 72, 125, 3 | 36.8% |
| `cards` | 88, 112, 0 | 44.0% |
| `cards-forced` | 92, 106, 2 | 46.5% |

The gain holds and is smaller: 7 to 10 points here against 16 to 18 above. The hand-made evaluation itself scored
5 points more on these openings, which shows how much one set of 100 openings moves a score. Both sets together
(400 games each): hand-made 34.3%, `cards` 46.0%, `cards-forced` 48.0%. The two tables cannot be told apart.

**1.4 s a move each, no endgame table, the openings of the baselines, `docs/pst-run2/timed`:**

| Evaluation | Wins, losses, draws | Score | Against the hand-made evaluation, game for game |
|---|---|---|---|
| Hand-made, old search (`docs/vs-java-run2`) | 59, 139, 2 | 30.0% | |
| Hand-made, new search (`docs/vs-java-run3/timed`) | 66, 132, 2 | 33.5% | |
| `cards` | 86, 110, 4 | 44.0% | 33 better, 11 worse |
| `cards-forced` | 98, 98, 4 | 50.0% | 44 better, 12 worse |

Both engines used the same time (0.93 s and 0.94 s a move on average). Two matches ran at once here, so four games
shared the machine where the baselines had two. The Java engine looked at as many positions a move as in the
baseline (5.1 million), so the machine was not slower for it.

**1.4 s a move each, fresh openings, `docs/pst-run3/timed`:** see "Results added later" at the end.

## What it costs

| Evaluation | Positions a second | Depth reached with 2,000,000 positions |
|---|---|---|
| Hand-made | 6.0 million | 8.5 |
| Fitted table | 5.3 million | 9.2 |

Measured on 12 positions. The table is slower for each position, because it looks up three numbers for every piece
and still works out the three old terms. It reaches deeper for the same number of positions all the same, which I
read as better move ordering from better scores, though I did not test that reading. In the timed match the engine
reached a mean depth of 14.4 on open positions, against 13.5 with the hand-made evaluation.

At 5.3 million positions a second the 8,050,000 positions of the web computer's setting take about 1.5 seconds, so
the 1.4 s clock now ends nearly every move. A move still never takes longer than the limit, but the same position
can get a different reply when the machine is busy.

## What was checked in the code

- **The search plays what was fitted.** A test holds the search's score equal to the fit's model of the same position,
  on 6,000 positions under two random tables.
- **The fit finds a table that made the results.** On results drawn from a table I chose, the fit's loss on left-out
  rows is within 0.004 of that table's own, and its values differ from the true ones by 0.05 on positions that
  spread over 0.8.
- **The games left out have no say in the fit.** Turning every left-out result upside down leaves the fitted table
  exactly as it was.
- **Symmetry.** A position scores the same from the other side of the table under any table, and the same as its
  mirror image under a fitted one.
- **A flat table is the old evaluation.** 100 points a piece and the old weights for the three terms give the same
  score as the hand-made evaluation without its race term.
- **Deliberate breaks.** I broke 14 things in a scratch copy, one at a time. Twelve failed a test straight away. The
  other two (left-out games fitted too, and the table setting ignored by the evaluation) did not, so I wrote a test
  for each and they now fail too.
- 80 Rust tests and 123 Python tests pass.

## Limits

- **One opponent.** Every strength number here is against one engine. Level with it is not "never loses a winnable
  position".
- **Chosen on the first openings.** `cards-forced` was the best of five at depth 6 on the same openings its 50.0% was
  measured on. The fresh-openings matches are the fairer size of the gain.
- **200 games a match.** About 3.5 points of noise, and about 5 points between two sets of openings.
- **The data is weak play.** The games were played at 20,000 positions a move by the hand-made evaluation. A table
  fitted to games played with the table itself, or at more positions a move, may be better. Tried later the same
  day: see "Second round of fitting". It gave 2 to 3 points.
- **Nothing was tuned.** The pull on the per-card numbers, the number of games and the features are all first
  choices. The per-card numbers came out small (16 points at most and under 2 on average, where a Student is
  about 100), and I do not know whether that is right or the pull is too strong. The second round found the pull
  was too strong.
- **Not played by a person yet.** No game against you has been played with the table.

## How to do it again

```
cd rust && cargo build --release
target/release/tune games --out ../data/selfplay-1 --games 100000 --nodes 20000 --threads 6 --seed 20261210
target/release/tune fit --data ../data/selfplay-1 --out table.txt --threads 6 --keep-forced
target/release/tune show table.txt
python3 tools/vs_java.py run --dir OUT --openings 100 --depth 6 --weights "qs=2 tt=1" --pst /full/path/table.txt \
    --classes /path/to/java/classes
```

`tools/pst-progress.sh DIR` shows the progress of `tune games`, and `tools/pst-match-progress.sh DIR TOTAL` the
progress of a set of matches. The run scripts with the exact commands are `docs/pst-run1/run.sh`,
`docs/pst-run2/run.sh` and `docs/pst-run3/run.sh`, and for the second round `docs/pst-run4/run.sh`, `confirm.sh`
and `deep.sh`. A table goes into the engine by copying it over
`rust/data/pst.txt` and building again. The web computer takes another table with `Computer(pst=FILE)` and the
hand-made weights with `Computer(pst=None)`.

## Results added later (10 Dec 2026, 21:36 IST)

**1.4 s a move each, no endgame table, fresh openings (seed 880000), `docs/pst-run3/timed`:**

| Evaluation | Wins, losses, draws | Score |
|---|---|---|
| Hand-made | 68, 127, 5 | 35.2% |
| `cards-forced` | 83, 112, 5 | 42.8% |

- Game for game: 33 better, 17 worse, 150 the same. A split that lopsided has a chance of 0.03 if nothing changed.
- With the first openings (400 games for each evaluation): hand-made 134 wins, 259 losses, 7 draws, 34.4%. Table 181
  wins, 210 losses, 9 draws, 46.4%. Game for game over both: 77 better, 29 worse.
- The 50.0% on the first openings was too kind, as expected for the best of five. The fresh openings say 42.8%.
  The engine is behind the Java engine by less than before, and not level with it.
- The machine was busier for this run. The Java engine looked at 4.5 million positions a move, against 5.1 million
  in the run before, and both engines had single moves over 2 seconds in the first minutes, when I was running
  the test suites. Both sides used the same time on average (0.92 s and 0.93 s).

**The table without the three old terms, both engines to depth 6, `docs/pst-run3/d6`:**

| Openings | With the terms (`cards-forced`) | Without (`forced-noterms`) |
|---|---|---|
| First (seed 770000) | 49.5% | 43.2% (86 wins, 113 losses, 1 draw) |
| Fresh (seed 880000) | 46.5% | 45.0% (90 wins, 110 losses, 0 draws) |
| Both | 48.0% | 44.1% |

The table without the terms is 13% faster for each position and scored 4 points less at equal depth, which 400
games cannot tell from zero. There is no sign that dropping the terms helps, so they stay.

## Second round of fitting (10 Dec 2026, 23:35 IST)

The first table was fitted on games played by the hand-made evaluation at 20,000 positions a move, with a pull on
the per-card numbers that was a first guess. This round plays new games with the table itself, tries other pulls,
and tests every table on openings that were used for nothing before. Scripts and tables are in `docs/pst-run4`.

**New games:** 100,000 games played with `cards-forced` at 40,000 positions a move (`data/selfplay-2`, 3,080,348
positions, seed 20261211, about 40 minutes on 6 threads).

**Tables** (all with `--keep-forced`):

| Name | Games fitted on | Pull on per-card numbers (`--l2`) | Loss on the games left out |
|---|---|---|---|
| `ref` | old (this is `cards-forced`) | 0.001 | 0.5078 on its own games |
| `gen2` | new | 0.001 | 0.4863 |
| `both` | old and new | 0.001 | 0.4970 |
| `both-tight` | old and new | 0.01 | 0.5000 |
| `both-loose` | old and new | 0.0001 | 0.4933 |
| `both-looser` | old and new | 0.00001 | 0.4902 |
| `gen2-loose` | new | 0.0001 | 0.4820 |

The losses of `gen2` and `gen2-loose` are on other games than the rest, so they compare only with each other.

**Matches against the Java engine, both engines held to the same depth:**

| Step | Depth | Openings | `ref` | `gen2` | `both` | `both-tight` | `both-loose` | `both-looser` | `gen2-loose` |
|---|---|---|---|---|---|---|---|---|---|
| Selection (`select/`) | 6 | seeds from 1000000, 996 games | 47.9% | 50.6% | 47.8% | 46.3% | 52.3% | | |
| Check (`confirm/`) | 6 | seeds from 2000000, 988 games | 48.5% | | | | 50.2% | 50.9% | 50.8% |
| Deeper (`deep/`) | 10 | seeds from 3000000, 994 games | 46.9% | | | | 50.1% | | |

`ref` against `both-loose`, game for game on the same openings:

| Step | Better | Worse | Chance of the split if nothing changed |
|---|---|---|---|
| Selection | 167 | 126 | 0.019, but `both-loose` was the best of four there |
| Check | 155 | 136 | 0.29 |
| Deeper | 150 | 116 | 0.043 |
| The two sets it was not chosen on, together | 305 | 252 | 0.028 |

Wins, losses and draws: selection `ref` 475, 516, 5 and `both-loose` 516, 471, 9. Check `ref` 476, 505, 7 and
`both-loose` 492, 488, 8. Deeper `ref` 455, 517, 22 and `both-loose` 488, 487, 19. Over the two sets it was not
chosen on (1,982 games each): `ref` 47.7%, `both-loose` 50.1%. No rule disagreements or errors in any match.

**What this shows**

- **The pull was too strong.** Tight, normal and loose scored 46.3%, 47.8% and 52.3% in the selection, and the loss
  on the games left out falls the same way. In `cards-forced` the per-card numbers were 16 points at most and 1.8
  on average. In `both-loose` they are 93 at most and 8.6 on average, where a Student is about 100.
- **The gain is small.** The selection said 4.4 points, the check said 1.7 and depth 10 said 3.2. So `both-loose`
  is worth about 2 to 3 points, where the first round was worth about 12. The 52.3% was the best of four and
  shrank on fresh openings, as the 50.0% of the first round did.
- **It did not fade with depth.** The card features of the morning lost their gain as the search got deeper. This
  gain is at least as large at depth 10 as at depth 6.
- **New games alone did little.** `both` (old and new games, old pull) scored the same as `ref`.
- **Looser than `both-loose` is not shown to help.** `both-looser` and `gen2-loose` scored 50.9% and 50.8% in the
  check against 50.2%, which is far inside the noise, and each has one match only.

**The rule and the decision.** The rule was fixed before the depth 10 run and is written in
`docs/pst-run4/deep.sh`: the built-in table changes only if `both-loose` scores above `ref` at depth 10 and the two
sets it was not chosen on give a chance below 0.05 together. Both held (50.1% against 46.9%, and 0.028). So
`rust/data/pst.txt` is now `both-loose`, tag `Pst(#a38d87e8)`. The file it replaced is kept as
`docs/pst-run4/replaced-built-in.txt` and is the same table as `docs/pst-run1/cards-forced.txt`, tag
`Pst(#098aa9ba)`. The web server was restarted at 23:33 IST. 80 Rust and 123 Python tests pass with the new table.

**What this does not show**

- **Nothing here was played at the 1.4 s clock.** A gain of 2 to 3 points needs about 2,000 games to see, and at the
  clock that is most of a day. Depth 10 is the closest stand-in that fits in an evening: the two tables cost the
  same for each position, so equal depth is equal time between them. At the clock the engine reaches about depth
  13.5 on open positions.
- **Level at equal depth is not level at the clock.** The Java engine reaches about one ply more in the same time,
  and the last clock figure for our engine was 46.4% with `cards-forced`.
- **One opponent, random openings**, as before.
- **Equal depth costs the two engines different time.** At depth 10 ours used 0.18 s a move and the Java engine
  0.10 s.

**Where the fitting stands.** Twice as much data, better games and a better pull together gave 2 to 3 points. More
of the same is unlikely to give much more, so the next gain has to come from somewhere else: the search (the Java
engine's extra ply), using the time the opponent thinks, or a different form for the evaluation.

## Third round: numbers by where a Master is (14 Dec 2026)

**The result first: they predict game results better and do not make the engine play better.** No table with
the new numbers scored above the built-in one against the Java engine, so by the rule fixed beforehand the
built-in table stays as it is. They did not win more far endgames either. The code for them was taken out of
the engine again the same day and is kept in `archive/2026-12-14-relative-numbers.tar.gz`. Scripts and tables
are in `docs/pst-run5`.

**Why it was tried.** The conversion test (`docs/conversion-test.md`) found that far endgame wins are given
away where the search sees no forced result and the evaluation picks the move. The table then knew a piece
only by its own square and the cards. It had no way to say that a Student beside the enemy Master is worth
more than the same Student far from it.

**What was added.** Four groups of numbers, each indexed by an offset on a 9 by 9 grid (4 rows and columns
either way), read from the owner's seat:

| Group | What it scores |
|---|---|
| `rel` | every piece, by the offset from it to the enemy Master |
| `relcards` | an extra on top of that for each card its owner holds |
| `relopp` | an extra for each card the enemy holds |
| `guard` | a Student, by the offset from it to its own Master |

That is 2,871 new numbers beside the 474 old ones, each in the same two versions (8 Students on the board, and
none). `rust/src/pst.rs` has the layout. One line of `rel` is dead by construction: the two Masters see each
other at the same offset, each from its own seat, so a number for a Master by the offset to the enemy Master
cancels in every position and stays zero.

**Tables.** All fitted on the same 200,000 games and with the same options as the built-in table, so the only
difference is the new groups and how hard they are pulled toward zero (`--l2-rel`):

| Name | What it has | Pull | Loss on the games left out |
|---|---|---|---|
| `base` | none of the new numbers | | 0.49329 |
| `rel-plain` | `rel` and `guard`, no card extras | 0.0001 | 0.48834 |
| `no-opp` | all but `relopp` | 0.0001 | 0.48714 |
| `full-tight` | all four | 0.001 | 0.48828 |
| `full` | all four | 0.0001 | 0.48534 |
| `full-loose` | all four | 0.00001 | 0.48394 |
| `full-looser` | all four | 0.000001 | 0.48374 |
| `full-free` | all four | none | 0.48386 |

`base` came out with exactly the numbers of the built-in table, so the changed fitting code still gives the
old result. Each group lowers the loss and the pull only raises it.

**What the fit found.** In `full-loose` a Student scores about 200 points more with the enemy Master on a
square next to it than far away, where a Student is worth about 100 on average. The card extras learned the
captures a card allows: a piece whose owner holds Tiger scores 147 (a Master) or 214 (a Student) more with the
enemy Master two squares straight ahead, which is where Tiger takes it.

**Matches against the Java engine**, both engines held to depth 6, 498 openings used for nothing before (seeds
from 8000000), both colours, with the search settings the computer plays with (`qs=9 evade=2`):

| Table | Wins | Losses | Draws | Score | Against `base`, game for game: better, worse, chance |
|---|---|---|---|---|---|
| `base` | 651 | 338 | 7 | 65.7% | |
| `rel-plain` | 641 | 334 | 21 | 65.4% | 123, 130, 0.71 |
| `full-loose` | 644 | 339 | 13 | 65.3% | 137, 143, 0.77 |
| `full-free` | 643 | 340 | 13 | 65.2% | 141, 148, 0.72 |
| `full-looser` | 631 | 350 | 15 | 64.1% | 134, 152, 0.32 |

There were no errors or rule disagreements in the 4,980 games. A thousand games has about 1.6 points of noise,
so the five scores are one score. `base` is at 65.7% here where round 2's tables were near 50% at depth 6.
The difference between then and now is the capture search of 11 Dec (`qs=9 evade=2` in place of `qs=2`),
which goes on past the nominal depth while the Java engine's depth is still 6. I did not run the old
setting on these openings, so that explanation is not measured here.

**The rule and the decision.** The rule was written at 14:47 IST, before any of these scores existed, in
`docs/pst-run5/deep.sh`: the pick is the best arm with the new numbers, and if none is above `base` the round
ends and the built-in table stays. None was, so it stays. The depth 10 match and the clock match of the rule
were not played.

**What this shows**

- **A better predictor is not a better player here.** The loss fell by 0.0096, more than the second round's
  change of pull gained (0.0037), and that round was worth 2 to 3 points. This one is worth nothing that a
  thousand games can see.
- **The likely reason, which I have not tested:** the fit is asked what a position is worth as it stands, and
  the engine only asks the evaluation about the positions at the end of its search, after the capture search
  has played the captures out. What the new numbers learned is largely what that search already sees: a piece
  next to the Master, a card that reaches it. So they add information to the fit and little to the engine.
- **The form of the evaluation was not the cheap gain it looked like.** If the evaluation is to get better
  from here, the fit has to be given the positions the search really evaluates, or results from deeper games,
  and not more numbers on the same data. That is an inference from one round.

**What this does not show**

- **Depth 6 only, one opponent.** A gain that only appears deeper, or at the clock, would have been missed. The
  rule accepted that risk on purpose: the new numbers cost time per position, so a table that is not ahead at
  equal depth has nothing to pay that cost with.
- **The games were the same shallow self-play games** as before (20,000 and 40,000 positions a move).
- **Far endgame wins are a different question** from a match score, and the one the numbers were proposed for.
  They were tested separately (next).

**Far endgame wins** (`docs/convert-run4`, part 4 of `docs/conversion-test.md`). The built-in table and
`full-looser` played the 3,734 positions of the conversion test at the same time, three play-outs each, so the
machine's load hit both alike. `full-looser` was chosen beforehand as the table with the lowest loss, and the
test was fixed beforehand too: on the 795 positions whose win is 47 plies or more away, the new table has to
win more with a chance below 0.05.

| Positions | Built-in table won | `full-looser` won | Only the built-in | Only `full-looser` | Chance if equal |
|---|---|---|---|---|---|
| Win 47 plies or more away (the judged set), 795 | 761 | 766 | 8 | 13 | 0.38 |
| Win 31 to 45 plies away, 693 | 692 | 691 | 1 | 0 | 1 |
| Win 29 plies or nearer, 2,246 | 2,246 | 2,246 | 0 | 0 | |
| All, 3,734 | 3,699 | 3,703 | 9 | 13 | 0.52 |

So the new numbers are not shown to help with far wins. The split leans their way (13 against 8), which is
what chance gives more often than one time in three. Their cost at the clock was small: open moves reached a
mean depth of 16.7 with them and 16.8 without.

**What happened to the code.** Two tests, no gain, so it does not stay in the engine: that is the standard the
cleanup of 10 Dec set for code that was measured as not helping. `rust/src/pst.rs` and `rust/src/tune.rs` are
back to what they were before the round, and the engine searched 55 positions exactly as the build before the
round did. The source with the new numbers in it is `archive/2026-12-14-relative-numbers.tar.gz`, and the
binaries that can read the tables of `docs/pst-run5` are in `docs/pst-run5/bin/` and `docs/convert-run4/bin/`.
What stayed from the round: the fitting tool refuses an on/off option that is not registered
(`FLAGS` in `rust/src/bin/tune.rs`), `tools/fit-progress.sh`, `tools/pair_matches.py` for the game-for-game
comparison, and the `--pst` option of `tools/convert_test.py`.

**What was checked in the code while it was in**

- With the built-in table the engine searched 55 positions exactly as the build before the change did (move,
  score, depth and positions searched), and `base` searched 31 positions exactly as the built-in table.
- 99 Rust tests (96 in the library, 3 for the fitting tool's options) and 156 Python tests passed.
- 18 deliberate breaks of the new code in a scratch copy: 16 were caught by a test. One changes no score at
  all (giving the Master the Student's `guard` number adds the same amount to both sides). One was a real gap:
  the pull toward zero on the new numbers could be removed and no test said so. A test was added and catches it.

**Two mistakes of mine in this round**

- The four new on/off options were not registered as flags in the fitting tool, so two fits failed and a third
  ran with only one of its two switches applied. The tool now refuses an on/off option that is not registered
  and has tests for it. The mislabelled table is in `docs/pst-run5/mislabelled/` with a note.
- A fit that was meant to sleep through a timed run woke up and ran beside it for about 20 seconds
  (`docs/conversion-test.md`, part 3, has what it touched).

