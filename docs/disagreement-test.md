# Quick engine against a deeper search of itself (10 Dec 2026)

Tool: `tools/disagree.py` (make, run, report). Run 1: `docs/disagree-run1/` (positions, one result line per position, `report.txt`). It took 32 minutes on three workers, median 15 s a position. Search budgets are position counts, not clock time, so it is repeatable on any load.

**Question.** On the positions the web computer actually faces, how often does its search (12,000,000 positions, about 10 plies) choose worse than the same engine with 10 times the positions (about 12 plies)?

**Positions.** 265: the 35 real computer moves in the three saved games, and 230 from 40 engine self-play games on random deals, taken every fourth ply. Openings that a 300,000-position search already calls decided were left out.

**Result.**
- The two searches chose a different move in 75 of 265 positions (28%).
- In 73 of those 75 the position was open afterwards. The quick move was worth less than the deep move by a median of 0.05 pawn, 0.25 at the 90th percentile and 0.64 at most. No disagreement cost a pawn. Each move was judged by searching the position after it with the deep budget; 20 of about 72 open disagreements came out in the quick move's favour, so differences of a few tenths are noise.
- One clear error: self-play 5038, ply 28 (id 261). The quick search chose Horse c2-c3 and rated it +0.45. Horse c2-b2 is a forced win in 12 plies by the deep search.
- The deep search saw a forced win for the side to move in 33 positions. The quick search already had it in view in 26. In the other 7 the quick search reached depth 10 to 12 and the win needed 12 to 14; in 5 it played the same move anyway, in 1 it played a different move that still keeps the win, and in 1 (id 261) it threw the win away.
- In the three games, the computer's real moves matched the deep search or were within 0.3 pawn, except game 3 ply 7 (Elephant a4-b4, -0.17 against +0.17 for Crab b5-b4) and ply 11 (Horse c5-d5, -0.22 against +0.09), which are both open positions.
- One row shows the yardstick's own limits: game 3 ply 21, the played move is a forced win in 14, while the move the deep search prefers is judged +1.73 by its child search. The deep search is not the truth.

**What it shows.** At this scale, 10 times the positions rarely changes the move in a way that matters. Depth looks like it is not the bottleneck.

**What it does not show.**
- The deep search uses the same evaluation, so an evaluation blind spot is invisible here. The earlier matches showed the evaluation still matters (the combined `playing` weights won 229 to 71 against the original).
- The positions are from engine play and three games against one beginner, which probably flatters the engine.
- It does not measure "never loses a winnable position". That needs an exact reference. The endgame table is one, for its one deal and up to 3 pieces a side.
- 265 positions with 1 clear error cannot give a rate: the error rate is somewhere between 0 and a few percent.
