# Search changes: the trap choice and the table of searched positions (10 Dec 2026)

Both were settings in the weights string (`trap=1`, `tt=1`) and were off by default when this was written. Since then the trap choice has been removed and `tt=1` is part of `weights playing`. Matches use the position-count
budget, and the equal-time comparisons give the candidate fewer positions so both sides spend the same time.

## The trap choice (`trap=1`)

**Removed on 10 Dec 2026**, because the test below found no measurable effect. The setting, `trap_pick` and
`tools/trap_test.py` are gone from the code, so this cannot be re-run as written. The source is in
`archive/2026-12-10-before-cleanup.tar.gz`.

When a search finds a forced loss, every move loses and the search already picks the one that loses slowest. The trap
choice then looks at the moves that lose equally slowly and takes the one after which the opponent has the fewest
replies that still win by force within the depth searched. A forced loss may use up to twice the position budget.
Nothing else changes: in positions that are not forced losses the move is identical (a test checks that).

**Test.** `tools/trap_test.py`: 400 engine self-play games from random deals (no tables, `Weights::PLAYING`, 200,000
positions a move). From each game, the first position where the side to move saw a forced loss at least 6 plies away.
That gave 306 positions. Each was played out twice by the engine that is lost (200,000 positions a move), with the trap
choice off and on, against an opponent that searches far fewer positions.

| Opponent positions a move | Not lost, trap off | Not lost, trap on | Trap run better | Worse | Same result |
|---|---|---|---|---|---|
| 10,000 | 12 of 306 | 14 of 306 | 2 | 0 | 304 |
| 2,000 | 40 of 306 | 40 of 306 | 2 | 2 | 302 |

**Reading.** It changes the result of about 1% of lost positions, in both directions at the weaker opponent, so there is
no measurable effect. I would not claim it helps. It is also not shown to hurt, and with this few differences the test
could not show either.

**Why the test may be too narrow.** The forced losses the engine can see at 200,000 positions are only 6 to 12 plies
away (6: 11 positions, 8: 204, 10: 74, 12: 17), so the opponent has little room to go wrong or to be tricked.
Positions that are lost for longer than the engine can see are never touched by the trap choice, because it acts only on
a proven forced loss. It also only counts replies that win within the same horizon, and it is untested against a human.
The 306 positions share a method of collection that picks the first visible loss in each game.

## The position table (`tt=1`)

A table of positions already searched, sized from the budget (up to 2^21 entries), with exact and bound values, the best
move kept for ordering, and mate distances shifted by ply. A result that passed through a repetition draw is not stored,
because it depends on the path. A stored value can still miss a repetition that only the current path creates, so the
matches below are what say whether that matters.

**Equal-time matches.** The table engine (`tt=1`) against the same weights without it, 300 games on 150 colour-swapped
random openings each, on the first deal's cards. The table engine is given fewer positions because each position costs
it more, and the measured thinking-time ratio A/B is reported with every result. A control, the plain engine against
itself, scored 50.0% at 100,000 and at 1,000,000 positions.

| Positions a move (B / A) | A score | Wins, draws, losses | Chance if equal | Time A/B |
|---|---|---|---|---|
| 100,000 / 86,765 | 58.8% | 176, 1, 123 | about 0.001 | 1.01 |
| 1,000,000 / 796,185 | 64.0% | 191 wins, 107 losses, 2 draws | under 0.0001 | 1.03 |
| 12,000,000 / 9,500,000 | 64.7% | 192, 4, 104 | under 0.0001 | 1.18 |
| 12,000,000 / 8,050,000 | 66.8% | 199, 3, 98 | under 0.0001 | 0.94 |

The first 12,000,000 run gave the table engine 18% more time than the plain one, because 9,500,000 was a guess extended
from the two smaller runs. The rerun cuts it to 8,050,000 (9,500,000 divided by 1.18) and the ratio came out at 0.94,
so the table engine spent 6% less time and scored the same or better. The two runs use the same openings. The
difference between them is within the noise, which is about 3 points at 300 games, and the ratio itself moves with how
busy the machine is.

**Reading.** The gain does not shrink as the budget grows, which the card features did (their gain vanished between
1,000,000 and 12,000,000). Limits: it is the engine against itself, on one deal, with random openings that are my
construction, and nothing here is a test against another engine or a person.

**In the web computer.** It plays with `tt=1` and a budget of 8,050,000 / 12,000,000 of the setting (about two thirds),
so the time per move stays the same. The saved game records both numbers.
