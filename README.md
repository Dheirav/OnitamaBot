# OnitamaBot

A rules engine, a computer player and a set of measurement tools for **Onitama**, the two-player board game by
Shimpei Sato (published by Arcane Wonders).

This is an unofficial research project. It is not connected to the designer or the publisher, and it contains none
of the game's artwork. If you like the game, buy it.

The question behind the project is how close a computer can get to **never losing a winnable position**, with at
most 1.5 seconds a move and no opening book. It is not solved. The sections below say what has been measured and
what has not.

![The web board: your cards and the computer's on the left, the board in the middle, the move history on the right](docs/board.png)

## What is in it

- **A Python rules engine** (`onitama/`) with all 16 cards of the base game, a terminal version and a local web
  board. It needs only the standard library.
- **A Rust engine** (`rust/`) with no dependencies, cross-checked move for move against the Python one.
- **Search:** alpha-beta with iterative deepening, a position table kept between moves, history move ordering,
  null-window searches, a capture search at the end of each line, thinking on the opponent's time, and several
  threads that share the position table (6 in the web game).
- **An endgame table** for the five cards of the current game, up to 3 pieces a side. The web board builds the part
  with at most 5 pieces in all (about 0.2 GB) when a game starts.
- **A fitted evaluation table**, learned from 200,000 self-play games.
- **Tools** for self-play, matches against another engine, and testing endgames against the exact answer.

## Run it

You need Python 3.12 and a Rust toolchain.

```bash
cd rust && cargo build --release && cd ..

python3 -m onitama                      # two players in the terminal
python3 -m onitama web                  # play the computer at http://127.0.0.1:8765
python3 -m onitama web --two-player     # two players on one screen
python3 -m onitama games                # list saved games
```

Without the Rust build, the terminal and two-player modes still work.

```bash
cd rust && cargo test --release && cd ..
python3 -m unittest discover -s tests
```

## How strong it is

The yardstick is [Maximilian Bennedich's Java engine](https://github.com/maxbennedich/onitama), the strongest
open one I found, driven through a small bridge in `tools/java/`. None of its code is in this repository.

**At the same clock (1.4 s a move):** 55.1% over 596 games (320 wins, 259 losses, 17 draws), measured on
11 December 2026 without the endgame table or thinking on the opponent's time. The first version of the Rust
engine that was audited scored 30.0%. It is one opponent, so this says it is about level with that engine or a
little ahead, and nothing about people.

**With 6 search threads**, which is what the web board uses since 15 December 2026, it beat the one-thread version
at the same clock (ahead on 32 openings and behind on 6, of 150 played with both colours) and scored 60.8% against
the Java engine where one thread scored 57.8% on the same 296 games. That second gap alone could be chance, and 6
threads use more of the machine than the Java engine does. `docs/threads.md` has the details.

**Endgames against the exact table:** 3,734 positions where the side to move has a forced win, 3 pieces a side,
four different deals, against a defender that never makes a mistake. Measured with one search thread.

| The win was this far away | Positions won |
|---|---|
| 29 plies or nearer | 2,246 of 2,246 |
| 31 to 45 plies | 99.7% |
| 47 to 69 plies | 98.9% |
| 71 plies or more | 93.1% |

So it still gives some long wins away. Positions with 7 or more pieces have not been measured this way, because
there is no exact table to check them against. How far the search gets depends on the machine, and these
figures move with it.

## What did not work

These are written up because they cost more time than the things that did.

- **Eight hand-written evaluation features** gained nothing in matches, or lost. They were removed.
- **Setting traps in lost positions** (preferring the move that leaves the opponent one good reply) had no
  measurable effect.
- **Scoring pieces by where the Masters are** predicted game results better and did not play any better, on two
  tests whose pass marks were fixed beforehand. See `docs/evaluation-table.md`.
- **Gains in self-play did not always carry over** to the other engine, which is why changes are now judged
  against it.

## Layout

| Path | What |
|---|---|
| `onitama/` | Python rules engine, terminal and web interfaces, the computer player, game records |
| `rust/` | Rust rules, search, endgame table, evaluation fitting (`tune`, `build_table`) |
| `tests/` | Python tests, including cross-checks against the Rust engine |
| `tools/` | Matches, self-play analysis, conversion tests, progress readers |
| `docs/` | One report per experiment, with the run scripts and fitted tables beside them |
| `archive/` | Source snapshots from before this was a git repository |
| `RULES.md` | The rules as implemented, with sources, and the choices the rulebook leaves open |
| `NEXT.md` | The live handover: current state, what was tried and what is open |

Where to start reading: `docs/SITUATION.md` for the overview, `docs/conversion-test.md` for the endgame test,
`docs/evaluation-table.md` for the fitted evaluation and `docs/ENGINE-AUDIT.md` for the search.

Raw game logs, endgame tables, self-play data and built binaries are too large to keep here. The run scripts under
`docs/` record what was run, but they use paths from the machine they ran on.

## Rules choices

The rulebook has no rule for a game that goes round in circles, so this project calls a third repetition of the
same position a draw. `RULES.md` lists this and the other edge cases.

## Licence

The code is MIT, see [LICENSE](LICENSE). That licence does not cover Onitama itself: the name, the game design and
its artwork belong to their owners. Card movement patterns are recorded here as facts about how the game is
played.
