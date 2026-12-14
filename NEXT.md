# Onitama: current state

Read this first. `RULES.md` holds the researched rules and how each fact was checked, so this file only says what exists and what to do next.

## What exists

- `onitama/cards.json`: the 16 base cards, moves as (forward, right) and the stamp colour. Generated from the card table in `RULES.md`, so change the table and the file together.
- `onitama/cards.py`: loads and validates the deck.
- `onitama/engine.py`: the rules. `Game.new(seed)` or `Game.from_cards(red_hand, blue_hand, spare)` to start, `game.legal_moves()` and `game.play(move)` to play, `game.result` is `"red"`, `"blue"`, `"draw"` or `None`, `game.render()` prints the board as text.
- `onitama/cli.py`: the terminal interface, two people at one keyboard. Start it with `python3 -m onitama` (add `--seed 3` to deal the same cards every time, `--no-color` for plain text). `Game.undo()` in the engine exists for its `undo` command.
- `onitama/server.py` and `onitama/web/`: the web board, see the web section below. `onitama/web/img/` holds the game's own artwork, which is not ours to share.
- `rust/`, `onitama/rustengine.py`, `tools/`: the fast core and the tools around it, see "The Rust core" below. `tools/gen_rust_cards.py` regenerates the Rust card table, `tools/match.py` plays matches.
- `PRODUCT.md` and `.impeccable/surfaces/onitama-web-index-html.md`: the product facts and the chosen look for the web board, written by the design flow.
- `tests/`: 87 tests, standard library only (they include a real HTTP round trip against the server, and the 14 Rust cross-check tests, which are skipped if the Rust binary is not built).

Run the tests from the project root with `python3 -m unittest discover -s tests`. There is no virtualenv because nothing outside the standard library is used. If a dependency is ever added, create `.venv/` and call `.venv/bin/python` by path.

## Choices that are ours, not the rulebook's

- **Threefold repetition is a draw.** A position is every pawn square, both hands, the spare card and whose turn it is. A pass counts as a move. The limit is `Game(repetition_limit=3)`.
- **Edge cases follow the plain reading of the official text** (any pawn can capture the Master, a Master on its own arch can be captured, a Student on the enemy arch does not win, no check rule). `RULES.md` quotes the sentences.

## How the interface works, and why

- **Cards are shown as grids, all five at once**, because every card is public and recognising a pattern is easier than remembering it. Only the player to move gets numbers on their cards.
- **Each card is drawn from its owner's seat.** Blue moves down the screen, so blue's cards are upside down, as on a real table. An `x` on a card is then the exact square the pawn lands on, so neither player has to flip anything in their head.
- **A move is a card, then a pawn, then a square**, and the squares the pawn can reach are marked on the board (`*` move, `!` capture). It also accepts the whole move in one line (`dragon c1 a3`, or `c1 a3` when only one card can make it), any case, and `a1-a3` or `a1a3`.
- **Mistakes are cheap.** `back` undoes a choice inside a move, `undo` takes back the last move (also after the game ends), and `quit` asks first once a game is under way. Error messages say what was wrong and what to type instead.
- **Colour is only a second signal.** Pieces also differ by letter (`r`/`R`, `b`/`B`), so it works in a pipe, with `NO_COLOR` and for colour-blind players. It needs a terminal at least 70 columns wide.
- For the terminal interface, the Impeccable skill's web flow (decision page, screenshots, finish reviewer) was not run, because it assumes a browser. Its Operate-mode rules were applied by hand.

## The web board

- **Start it** with `python3 -m onitama web` (add `--port 9000` or `--seed 3`) and open http://127.0.0.1:8765/ . A small standard-library server owns the engine, and the page (plain HTML, CSS and JavaScript, no build, no external fonts) only draws what it is sent. `?seed=3` in the address deals a repeatable game.
- **The layout is the owner's sketch**: the cards of the player not on the move at the top left, the spare card in the middle left, the cards of the player on the move at the bottom left, the board in the middle, the history on the right. At 1180px wide and below it stacks: board, then your cards, then the opponent's cards and the spare, then the history, with Undo, New game and Flip board fixed to the bottom of the screen.
- **The look is the game's own artwork, by the owner's choice.** The painted mat is the board. It is cropped top and bottom (centred, `object-fit: cover`) so the board can be wide, about 615px at 1440x900 with 111px squares, and the 5 by 5 buttons are laid over its painted grid using fractions measured from the full picture; they stay within about 2px of the painted lines at every size. The cards are kept slim (about 180px) so the board gets the room. gold paper is the page, cream parchment is every panel, and the printed card face is every card with the move pattern drawn into its pale square. The files are in `onitama/web/img/` and `img/README.md` says where each came from. **It is Arcane Wonders' artwork, so do not publish or share the project with those images in it.** The mat is only 256 pixels wide in the rulebook, so it is soft at full size.
- **The server is the only authority on rules.** `Session` in `server.py` holds one `Game` behind a lock. The API is `GET /api/state`, `POST /api/new` (optional `{"seed": 3}`), `POST /api/move` (`{"card", "src", "dst"}`, with `src` and `dst` null for a forced pass) and `POST /api/undo`. Every call returns the whole state: pieces, hands, spare, legal moves, a reach list for each card, the move record, the result and how often the position has occurred. Illegal moves get a 400 and a message. It binds to 127.0.0.1 and serves only a fixed list of files.
- **A computer opponent plugs in on the server side.** A player of any kind only has to submit a move through `Session.move`, so the page does not change. This is the main goal the owner stated.
- **A move is three clicks**: a card (or key 1 or 2), a pawn, a square. Jade squares are where the pawn can go, a red ring marks a capture, a gold frame marks pawns you can pick. Hovering any card previews where it could go (dashed, in its owner's colour, with a number where two pawns reach the same square). `U` undoes, `Esc` clears the choice, and the selected card has a "Change" tag.
- **The board turns to face the player on the move** by default, so your cards are always at the bottom with your pieces. "Flip board" switches that off. **Cards are always drawn as printed** (the owner's forward is the top of the card, for both colours, flipped or not), so Boar always reads as forward, left and right. The dashed preview on the board is drawn where the pawns really land. Until 9 Dec 2026 the cards were drawn in screen orientation instead, which made blue's Boar look like it moved backward; the owner pointed that out.
- **Card face colours** (`tint` in `cards.json`) are drawing only: green cards are the left-right symmetrical ones, red lean right, blue lean left, as on the real cards.
- Checked in a real browser (Chromium through Playwright) at 1440x900, 1280x720, 1024x768 and 390x844, through a full game, with no scrolling needed at the first two. Not checked: Safari and Firefox, a screen reader, and the forced-pass screen in the browser (only its server side is tested).
- Single-key shortcuts (1, 2, U) work anywhere on the page, which an accessibility checklist would ask to be switchable. Not done.
- The earlier "airport signs" look (yellow means your next step) and its two alternate themes were replaced by this one, and are recorded only in the git-less history of this conversation.

## Playing against the computer (10 Dec 2026)

`python3 -m onitama web` now starts against the computer, with you as red; the page has "Opponent" and "You play" choices for the next game (computer or another person, red, blue or random). The computer is the Rust engine at `Weights::PLAYING` with a fixed 12,000,000 positions per move (about 1.3 seconds here; change with `--positions`). It is repeatable: the same position always gets the same reply. After your move the page shows it at once and asks for the reply with a second request (`/api/computer`). Undo takes back your move and the reply together. `--two-player` starts in two-player mode, `--human red|blue|random` picks your colour, `--table FILE` loads an endgame table (it only helps for the deal it was built for), `--no-record` saves nothing.

**Every game is saved** as `games/<date>-<time>-vs-computer.json` (IST), rewritten after every move, so an abandoned game is kept. A file holds the deal and first mover, each move with who played it and how long they took, the computer's depth, score and time for each of its moves, take-backs (the undone moves stay in the file), the result, and an empty `notes` field you can type in. Read them with `python3 -m onitama games` (list) and `python3 -m onitama games show N [--at MOVE]` (moves and the board at any move). Code: `onitama/record.py`, `onitama/computer.py`, `onitama/games.py`, the session in `onitama/server.py`; tests in `tests/test_play_computer.py`. The `games/` folder is your own data: it is not generated and nothing deletes it.

**Time limit.** The first three games showed 11 of 23 full-length computer moves over 1.5 seconds (up to 1.69 s), because 12,000,000 positions takes longer when the machine is busy with other jobs. The search now also has a clock backstop: `go <nodes> [maxdepth] [msec]`, and the web computer uses 1,400 ms, falling back to the last finished depth. With the machine busy, 16 searches all came in at 1.40 s or less. Consequence: when the machine is busy the position budget is not always reached, so the same position can then get a different reply; on an idle machine it is still repeatable. The web server only picks this up after a restart.

**Quick against deep (10 Dec 2026).** `tools/disagree.py` compares the web computer's search with 10 times the positions on 265 positions; results in `docs/disagreement-test.md`. Short version: 28% of moves differ, none by a pawn or more, one clear error (a forced win in 12 missed). It suggests depth is not the bottleneck, but it cannot see evaluation errors because both searches share the evaluation.

**Weight tuning (10 Dec 2026).** `tools/tune.py` (removed since, see "Cleanup and search rebuild" below) tried one-step changes to `race`, `atk_master`, `mobility` and `escapes` over four rounds (32 matches of 300 games). Nothing passed the gates, so `Weights::PLAYING` is unchanged. Noise at 300 games is about 5 points. Details in `docs/evaluation-experiments.md`.

**Small table (10 Dec 2026).** A 2-pieces-a-side table for one deal is 9.95 MB and builds in 1.2 s; against the same engine without a table it scored 53.4% at 100,000 positions a move and 53.0% at 1,000,000 (600 games each), against 59.7% for the 3-pieces-a-side table (1.17 GB, 5.5 min) at 100,000. Details in `docs/table-size-match.md`. **Wired in (10 Dec 2026):** the web computer now builds the 2-piece table for each new deal in a second engine process in the background (engine commands `table build <k> [threads]` and `table save FILE`; `Computer(table_k=2)`, `0` turns it off, `--table FILE` still wins) and loads it into the playing engine when ready (about a second after the game starts). A move asked for before then is searched without it, which cannot matter at the start of a game. Each recorded computer move says whether a table was in use. Expected gain: about 3 points against the same engine without it, borderline significant (see the table-size doc).

**Card-aware features (10 Dec 2026, removed since, see "Cleanup and search rebuild" below).** Added `hand_power`, `spare_power`, `spare_moves`, `guard` (off by default), a `features` engine command, `tools/fit_eval.py` (fit features to deeper-search scores) and `tools/compare.py` (candidates at equal time). `spare_moves=2` won 56.8% over 600 games at 100,000 positions a move, 53.7% at 1,000,000 and 47.0% at 12,000,000, so it was not adopted; `Weights::PLAYING` is unchanged. Gains found at a shallow budget do not carry to the real one. Details in `docs/evaluation-experiments.md`. Still pending from earlier: the running web server has the old code (no clock stop, no per-deal table) until restarted.

Not checked: Safari and Firefox, a screen reader, a phone-sized screen with the new controls, a game played to the end in the browser by a person.

## The Rust core (step 1 of the computer opponent)

The goal is an opponent that is deterministic, plays both colours, thinks for at most 1.5 s and never loses a winnable position. The research behind the plan is in this conversation's history, not in a file yet: nobody has solved real 5x5 Onitama, the best published engine (Bennedich, Java) is plain alpha-beta, and the practical route is a fast search plus small exact endgame tables built per deal.

- **Build:** `cd rust && cargo build --release`. Rust is installed under `~/.cargo` (not on the default PATH here: `export PATH=$HOME/.cargo/bin:$PATH`). No crates are used, so there is nothing to fetch.
- **Layout:** `rust/src/rules.rs` (bitboard state, move generation, `apply`, perft, text form of a position), `game.rs` (history, undo, threefold repetition), `search.rs` (negamax alpha-beta, iterative deepening, node budget), `main.rs` (the text protocol, documented at its top), `cards_data.rs` (generated, see below).
- **Card data has one source:** `onitama/cards.json`. Run `python3 tools/gen_rust_cards.py` after changing it. A test fails if the generated file is stale. Card ids are the names sorted alphabetically.
- **Python side:** `onitama/rustengine.py` starts the binary and talks to it over a pipe (`RustEngine`), and `RustPlayer(engine, nodes).choose(game)` returns a move for a Python `Game`. It is not wired into the CLI or the web board yet.
- **Repeatable by design:** work is limited by a count of positions, never by a clock, and the search is single-threaded, so the same position and budget always give the same move. Ties keep the move generator's fixed order.
- **Scores:** a win scores `30000 - plies`, so it takes the quickest win and, when losing, the slowest loss. Beyond `29000` the result is forced (the `go` reply says `win` or `loss`, otherwise `open`).
- **Tests:** `cargo test --release` in `rust/` (23 unit tests) and `python3 -m unittest tests.test_rust_oracle` (14 tests, skipped if the binary is not built). The oracle replays 120 random games through both engines and compares every legal-move list and every position (about 5000 plies), compares perft on several deals and mid-game positions, replays the repetition cycle, and checks the search (legal, repeatable, finds a win in one, its forced losses are real, and it does not lose to a random mover as either colour).
- **Checked by breaking things:** 8 deliberate rule breaks in a scratch copy (blue not flipped, Student wins on the arch, spare card, any capture wins, repetition limit, no pass swap, landing on own pawn, search ignoring repetition) were each caught, six by the Python oracle and two by the Rust unit tests. **Not covered:** the move ordering. Breaking it changes only speed, and no test asserts a speed.
- **Measured (this machine, 8 cores, one thread used):** about 15.6 million positions per second, no transposition table, placeholder evaluation. From the start position, 30 million positions reaches depth 12. Against a random mover: 200 wins in 200 games (both colours, 20,000 positions per move). A 1,000,000-position budget beats a 20,000-position budget in 116 of 120 games, and loses 4, so depth matters. Tool: `python3 tools/match.py --games 40 --nodes 200000 [--vs 50000]`.
- **A pass cannot happen with the real 16 cards in any position we saw**, so the Rust pass path is tested with an artificial position (red owns every square) and the Python tests use a made-up deck.

### Not done in the core (in the order I would do it)

1. ~~Virtual-table experiment~~ **Done, see `docs/virtual-table-experiment.md`.** Result: in strong games (1,000,000 positions per move) 44% of all positions have at most 3 pieces a side, and those slices total only 2.33 billion states per deal (about 0.6 GB at 2 bits). The 4v4 slice holds 16% but is 18 GB, and the 5v5 slice holds 33% but is 309 GB, out of reach. So the first table to build is every slice with at most 3 pieces a side. `tools/virtual_table.py` regenerates the numbers.
2. **Transposition table, quiescence on captures and wins, better move ordering** (these are what the other engines gained most from), then **a tuned evaluation** (the placeholder is material plus a Master race term).
3. ~~Endgame tables, k=3~~ **Built and verified for one deal (Tiger, Ox, Crane, Monkey, Dragon); not yet used by the search.** Code: `rust/src/table.rs`, command `rust/target/release/build_table <k> <cards> [--verify] [--save FILE]`, progress reader `tools/table-progress.sh`. Measured on 9 Dec 2026 on 8 threads while another job used about 3 cores: 1,166,670,000 stored states (1.17 GB, one byte each), 1,075,280,850 of them real positions; setup 19.5 s, backward build 203 s, forward check 105 s with 0 mismatches; longest forced result 78 plies; only 23,036 draws (all in slices with 2 or 3 pieces on both sides). Only red-to-move positions are stored (180-degree symmetry). Memory is the one array, so it fits easily; a distance over 254 plies would panic the build. The table is per deal, so a real game needs it rebuilt (about 5 minutes) or loaded from disk, and 4,368 deals at 1.17 GB each is not storable, so the opponent must build the table for the deal at game start or once per deal it meets. Whether that is acceptable for a 1.5 s per-move limit is still open. Tests: see `table::tests` (naive solver for k=1, 1 thread equals 8 threads, forward check, corruption caught).
   **Wired into the search and measured (9 Dec 2026).** `search_with_table` scores any position the table covers exactly (win and loss distances, draws), after the repetition check. Engine commands `table load FILE`, `table off`, `probe`; Python `RustEngine.load_table/table_off/probe`. Tests in `search::tests` (agreement with a plain search on 150+ k=1 positions, chosen move versus the table for win/loss/draw, repeatability, no change outside its reach); four deliberate breakages were all caught. Match: `tools/match_table.py` (same engine with and without the table, equal positions per move, 300 openings of 6 random plies each played with colours swapped, openings already decided by a 300,000-position search skipped; progress reader `tools/match-progress.sh`). Result for the one deal the table was built for: the table engine won 375, 367 and 362 of 600 games at 20,000, 100,000 and 1,000,000 positions per move, lost 225, 233 and 238, no draws. In colour-swapped pairs it won both games 82, 71 and 65 times and lost both 7, 4 and 3 times (sign test p below 1e-15). The table changed 1149, 1286 and 1420 of its moves. The edge may shrink as the budget grows, but the differences between budgets are within noise and were not tested. Limits: one deal; random openings are my construction; it still loses about 40% of games against the same engine without a table, because those positions are not decided by the endgame.
   **Evaluation and end-of-lookahead work (10 Dec 2026), see `docs/evaluation-experiments.md`.** `rust/src/eval.rs` is a weighted sum of named features (all mine minus theirs); default weights are the original evaluation, checked by a test. `qs` in the weights sets the end of the lookahead (1 = does the side to move win at once, 2+ = play out captures). `Weights::PLAYING` (`qs=2, atk_master=40, escapes=10, mobility=3`) is the best setting so far: it beat the original 239 to 61 on fresh openings and 229 to 71 at equal thinking time (60,600 positions against 100,000). A new engine process starts on the original evaluation; send `weights playing` (Python `use_playing_strength()`) to use the better one. Engine commands: `weights default|playing|name=value ...`. Tools: `tools/match_eval.py` (A against B, paired openings, `--nodes-a` for equal time), `tools/agent_game.py` (turn-by-turn harness for a player without a terminal, reasons required). `hanging` did nothing and `atk_students=20` lost; weights are untuned first guesses. Not yet done: tuning the weights, card-value terms, a position memory (transposition table), the table's cost per deal, and connecting any of this to the web board.
4. **Trap tie-break at the root** (when losing, prefer the line that leaves the opponent one non-losing reply each turn). Built, tested on 306 lost positions with no measurable effect (docs/search-experiments.md), and removed on 10 Dec 2026.
5. **Wire it into the web board and the terminal interface** as a player (see "A computer opponent plugs in on the server side" above).
6. A per-deal **proof search for one deal** as a research experiment.

## Not done

- No computer opponent in either interface yet. The Rust core can already play (see above) but is not connected to them.
- Not looked at: the colours on a light-background terminal, terminals narrower than 70 columns, a screen reader, and a very long game (the screen scrolls, it does not redraw in place).
- The first player in `Game.new` comes from the spare card's stamp, as in the real game.
- Expansions (Way of the Wind, Sensei's Path, Light and Shadow) are out of scope, and only the 2015 base rulebook was checked.

## Table without the 3v3 slice (10 Dec 2026)

`Table::layout_capped(deal, k, max_total)` / `build_capped` store only slices with a + b at most `max_total`
(`build_table 3 CARDS --max-total 5`; engine `table build 3 <threads|0> 5`; Python `build_table(3, max_total=5)`). File
format is now ONITBL02 with the cap; ONITBL01 files still load. k=3 with max_total=5: 0.21 GB, 39 s, exact (forward
check and a full comparison with the 1.17 GB table both clean). Match vs no table, same 300 openings: 56.9% at 100,000
positions a move and 57.2% at 1,000,000 (2-piece table 53.4% and 53.0%, full 3-piece 59.7% at 100,000). Details in
`docs/table-size-match.md`.

Five other deals (slow sideways, fast forward, backward-heavy, mixed, mirrored sideways): 57 to 66 s each including the
forward check, 0 mismatches over 193,854,150 positions each, longest forced result 72 to 131 plies (a byte holds up to
254), draws 3,672 to 79,142. No play strength was measured on those deals, only that the table builds and checks out.

The web computer now builds this table for each deal (`DEFAULT_TABLE_K = 3`, `DEFAULT_TABLE_MAX_TOTAL = 5` in
`onitama/computer.py`), on half the cores so the search keeps running, and switches to it when ready (about a minute,
longer when the machine is busy; until then the first moves use no table). It needs about 0.4 GB while building and
loading. `Computer(table_k=2)` gives the old 10 MB table; `table_k=0` none. The server needs a restart to pick this up.

Table match on three other deals (100,000 positions a move, 600 games each, details in `docs/table-size-match.md`):
72.8%, 74.3% and 59.5% against no table, against 56.9% on the first deal. The deals with long forced results gain most.

## Position table in the web computer (10 Dec 2026)

- The computer now searches with `tt=1` (the table of positions already seen, docs/search-experiments.md). Equal-time
  matches at 12,000,000 positions a move: 64.7% with a time ratio of 1.18 (too much time for the table engine), then
  66.8% with the budget cut to 8,050,000 and a ratio of 0.94. Earlier budgets: 58.8% at 100,000 and 64.0% at 1,000,000.
  Engine against itself on one deal only.
- `Computer(tt=True)` is the default. It gives the search `positions * TT_SHARE` (8,050,000 / 12,000,000), so a move takes
  the same time as before. `describe()` records `position_table` and `positions_searched_per_move` next to
  `positions_per_move`, which is still the setting.
- Tests: `test_the_position_table_is_on_with_a_smaller_budget_so_the_time_is_the_same` and
  `test_a_search_with_the_position_table_looks_at_about_two_thirds_of_the_positions`. I broke three things in a scratch
  copy (never setting `tt=1`, never scaling the budget, scaling it in the record but not in the search) and the tests
  failed each time. A first run of that check looked like a pass because stale bytecode survived a same-size edit, so
  clear `__pycache__` or set `PYTHONDONTWRITEBYTECODE=1` when mutating.
- Since then: the trap choice was removed, the engine was tested against another engine (docs/ENGINE-AUDIT.md), and
  history ordering is in ("Cleanup and search rebuild" below).

## Snapshot of where things stand

`docs/SITUATION.md` (10 Dec 2026, 16:25 IST) is a one-page picture of the computer opponent: what exists, how strong it is and how far to trust each number, why it is probably behind the Java engine, and the next steps. The match against the Java engine (`docs/vs-java-run2`) was still running when it was written.

## Engine audit (10 Dec 2026)

`docs/ENGINE-AUDIT.md` is the audit of the playing engine against Bennedich's Java engine: 30.0% at the same clock, 32 to 34% at equal depth, about level when ours searches two plies deeper. It lists the measured causes (evaluation worth about two plies, five times the search work for the same depth, 44% of each search discarded, half the position table unreachable because of `| 1` in `position_key`) and the order of work. The experiments ran in a scratch copy, so none of the fixes is in the engine yet. `tools/vs_java.py` has an equal-depth mode (`--depth`, `--our-depth`, `--weights`), and its Java side is `tools/java/Bridge.java`, which now takes an optional depth.

## Cleanup and search rebuild (10 Dec 2026)

Steps 1 and 2 of the audit's plan are done. The engine is smaller and it searches about 1.4 plies deeper in the same
time, but the score against the Java engine moved by less than the noise. That is the result to remember: the search
was a real inefficiency and it is fixed, while the gap to his engine is in the evaluation.

**Removed (step 1).** The eight evaluation terms that were switched off (`atk_students`, `advance`, `center`,
`hanging`, `hand_power`, `spare_power`, `spare_moves`, `guard`), the `features` command, the trap choice (`trap=1`),
and the tools `fit_eval.py`, `tune.py`, `trap_test.py`, `fit-progress.sh` and `tune-progress.sh`. The project has no
version control, so the source as it was before is in `archive/2026-12-10-before-cleanup.tar.gz`. The weight tuning,
the feature fit and the trap test cannot be re-run as written. The cleaned engine gave the same move, score, depth and
position count as the old binary on 120 of 120 searches.

**Rebuilt (step 2), all in `rust/src/search.rs`.**
- **History table:** a quiet move that cuts the search off gets credit `depth * depth`, and quiet moves are tried in
  order of credit. It is cleared for every search, so a search still depends only on the position and the budget.
- **Null-window search** at interior nodes and at the root: the first move gets the full window and the others a
  zero-width one, with a full search only when one of them beats it.
- **The table's move first:** it is tried before the others are generated, after a legality check (`playable`),
  because two positions can share a key and the stored move may belong to the other one.
- **Table slots:** the slot comes from the key's high bits and `| 1` is gone from `position_key`. Before, only odd
  slots could be reached, so half the table was never used.
- **The unfinished pass is used** (`keep_from_unfinished_pass`). When the budget or the clock stops a pass part way,
  the engine plays the best move that pass had finished, where it used to throw the whole pass away.
- **`reach` once per side** in `evaluate`, where it used to be worked out again for each term.
- **`Weights::PLAYING` now has `tt: 1`**, so `weights playing` is exactly what the web computer plays.
  `tools/match_table.py` and `tools/disagree.py` call it, so they now run with the position table on. `Computer` sets
  `tt` itself either way.

**What was checked.**
- **Same values:** without the position table, ordering and the null window can change only the work and never the
  value at a fixed depth. The new search returned the old search's exact score on all 960 searches compared (40
  positions, depths 1 to 8, three weight settings), and a test compares it with a minimax that has no pruning at all
  on 196 positions.
- **Less work:** to depth 8 without the table it looks at 0.34 times the positions (0.42 times the time). With the
  table it is 0.59 at depth 8, 0.53 at depth 9 and 0.45 at depth 10 (time 0.86, 0.75, 0.59).
- **Deeper in the same time:** in the web computer's setting, on 38 open positions, mean depth 15.0 against 13.7,
  and the same move in 33 of 38. Each position costs more (5.5 against 6.4 million a second).
- **Unfinished pass:** it changes the move in about 9% of searches stopped by the budget (142 of 1,605 at 20,000
  positions, 52 of 566 at 300,000), and the move it plays was better one ply deeper in each of those.
- **One rule is unproven.** When the stopped pass shows that every finished move loses by force, the engine plays a
  move that pass had not reached. That happened 5 times in 2,171 stopped searches. The move escaped the forced loss
  twice and lost at least as fast three times.
- **Mutation check:** nine of ten deliberate breaks were caught. The one that was not (crediting captures in the
  history table too) changes only the amount of work.
- **Tests:** 62 Rust and 121 Python tests pass.

**Against the Java engine** (`docs/vs-java-run3`, the same 100 openings with both colours as the baselines, engine
snapshot `/tmp/claude-1000/s/560724012794/scratchpad/engine-new`).

| Match | Before | After | What it says |
|---|---|---|---|
| Both engines to depth 6, no clock | 62 wins, 135 losses, 3 draws, 31.8% | 62 wins, 135 losses, 3 draws, 31.8% | 199 of 200 games are the same move for move, with 0.67 times the positions. The search returns the same values with less work. |
| 1.4 s a move each, no endgame table | 59 wins, 139 losses, 2 draws, 30.0% | 66 wins, 132 losses, 2 draws, 33.5% | Not a measured gain. Game for game (same opening, same colour): 22 better, 14 worse, 164 the same, and a split that lopsided has a chance of 0.24 if nothing changed. |

- **Depth in the timed match:** on open positions ours reached a mean depth of 13.5, against 12.1 before, so 1.4
  plies more. Both engines used the same time (0.88 s and 0.89 s a move on average) and there were no rule
  disagreements or errors in 400 games.
- **Why the score did not follow the depth:** at depth 6, two extra plies were worth 23 points (31.8% to 55.0% in the
  audit). At depth 12 to 13, 1.4 extra plies were worth 3.5 points at most, which 200 games cannot tell from zero.
  This matches the disagreement test, where ten times the positions rarely changed a move. Depth is not what the
  engine is short of. Its judgement of a position is.
- **Budget and clock:** `TT_SHARE` and the 12,000,000 setting were left as they were. The machine was quieter for
  this run, so 59% of our open-position moves stopped on the position budget and 41% on the clock (before: 22% and
  78%). The mean was 1.34 s of the 1.4 s, so about 4% of the clock went unused.
- **Limits:** one opponent, random openings that are my construction, 200 games (about 3.5 points of noise), and the
  two runs were hours apart on a machine with a different load.

**A mistake in my own tool.** `tools/vs-java-steps-progress.sh` printed "step 2 has not started" for the whole timed
match, because it looked for a file the run never writes. It now takes the end of step 1 as the start of step 2, and
`tools/vs-java-progress.sh` takes the start file as a third argument.

**Web server:** restarted at 18:40 IST on 10 Dec 2026, with no game in progress, so it plays with the new engine.

**Next, from the audit:** the tuned evaluation (scores per piece type, square and game phase, later per card, fitted
from game results), measured against the Java engine at equal depth, where the target is 50%. After that, thinking on
the opponent's time and keeping the position table between moves.

## Fitted evaluation table (10 Dec 2026, evening)

Step 3 of the audit's plan. `docs/evaluation-table.md` has the method, every match and the limits. In short:

- **What changed:** the evaluation is a table of 948 numbers fitted from 100,000 self-play games (`rust/src/pst.rs`,
  `rust/src/tune.rs`, the tool `rust/src/bin/tune.rs`, the table `rust/data/pst.txt`). The hand-made weights are
  still in the engine and are what `weights playing` means. The table is switched on with `pst built-in` or
  `pst FILE` after the `weights` command.
- **Result against the Java engine at 1.4 s a move, 400 games over two sets of openings:** 46.4% with the table,
  34.4% with the hand-made weights and the same search. Game for game: 77 better, 29 worse.
- **The two sets disagree on the size:** 50.0% against 33.5% on the first openings, where the table was also the
  best of five, and 42.8% against 35.2% on fresh ones (`docs/pst-run3/timed`). The fresh figure is the fairer one.
  The engine is closer to the Java engine and still behind it.
- **The web computer plays with the table** (`Computer(pst="built-in")` is the default, `pst=None` is the hand-made
  weights). The server was restarted at 20:40 IST. A saved game shows `evaluation_table: built-in` and the table's
  tag, `Pst(#098aa9ba)` for games before 23:33 IST and `Pst(#a38d87e8)` after it (second round, below).
- **`tools/vs_java.py --pst`** takes a file, `built-in` or `off`. The default is `off`, the hand-made weights, so the
  old command lines still mean what they meant.
- **The clock now ends nearly every move.** The table costs more for each position (5.3 against 6.0 million a
  second), so 8,050,000 positions take about 1.5 s and the 1.4 s backstop stops the search first. `TT_SHARE` and
  the 12,000,000 setting were left alone.
- **Data:** `data/selfplay-1` is 251 MB and can be made again in 20 minutes from the command in the doc.
- **Tests:** 80 Rust and 123 Python tests pass. Fourteen deliberate breaks of the new code are all caught, two of
  them only after I added a test for each.

**A mistake in my own measuring.** While the fresh-openings timed match (`docs/pst-run3/timed`) was in its first
minutes I ran the Rust and Python test suites, which loaded the machine. Both engines in those games were slowed
alike, and it touches about the first 20 of 400 games.

**Open, in the order I would do it:**
1. Play it yourself. No game against a person has been played with the table.
2. Done, small gain: fitted again on games played with the table (second round, below).
3. Done: the pull on the per-card numbers was too strong. A tenth of it is what the built-in table uses now.
4. Done, no gain: a table without the three old terms (`docs/pst-run3/forced-noterms.txt`) is 13% faster for each
   position and scored 44.1% at depth 6 over both sets of openings, against 48.0% with the terms. The terms stay.
5. Thinking on the opponent's time and keeping the position table between moves (the audit's last step).

## Second round of fitting (10 Dec 2026, 23:35 IST)

`docs/evaluation-table.md`, section "Second round of fitting", has every table and match. In short:

- **What was done:** 100,000 new games played with the first table at 40,000 positions a move (`data/selfplay-2`,
  about 250 MB), six new tables fitted, and three steps of matches against the Java engine on openings used for
  nothing before (`docs/pst-run4`: `select/`, `confirm/`, `deep/`).
- **The built-in table is now `both-loose`:** old and new games together, a tenth of the pull on the per-card
  numbers (`--l2 1e-4`). Tag `Pst(#a38d87e8)`. The file it replaced is `docs/pst-run4/replaced-built-in.txt`.
- **Result, both engines held to depth 10, 994 games each on the same openings:** 50.1% with the new table, 46.9%
  with the old one (150 results better, 116 worse, chance 0.043). At depth 6 on the check openings: 50.2% against
  48.5% (chance 0.29). The two sets together: 305 better, 252 worse, chance 0.028.
- **Size:** about 2 to 3 points. The selection had said 4.4, which was the best of four.
- **Not measured at the 1.4 s clock.** A gain that small needs about 2,000 games. The last clock figure is still
  46.4%, measured with the old table.
- **The web server was restarted at 23:33 IST** with the new table. No game was in progress.
- **Tests:** 80 Rust and 123 Python tests pass with the new table.
- **Progress reader:** `tools/pst-match-progress.sh` printed "tables fitted: 0" for runs laid out like `pst-run4`.
  Fixed on 11 Dec: the line only shows for a run that fits tables.

**What the round says about the next step.** Twice the data, better games and a better pull gave 2 to 3 points, so
more fitting of this table is unlikely to close the gap. What is left, in the order I would do it:
1. Play it yourself.
2. Done (11 Dec): the position table is kept between moves and the computer thinks on the opponent's time. See
   "Thinking time" below.
3. Search: the Java engine reaches about one ply more in the same time. A fuller capture search at the leaves is
   the main thing it has that ours lacks.
4. A different form for the evaluation (for example numbers for pairs of cards, or for the card the opponent gets
   next), fitted the same way. Larger job, unknown gain.

## Thinking time (11 Dec 2026, 01:15 IST)

`docs/thinking-time.md` has the design, every measurement and the limits. In short:

- **What changed:** the engine keeps its table of positions between moves (`weights tt=2`, 96 MB) and thinks about
  the position the human is looking at (`ponder <positions> [msec]`, ended by any command). `Computer` does both by
  default (`keep=True`, `ponder_ms=30000`), and the web session starts and stops the thinking.
- **Result on the 6 saved games against a person:** the reply is 0.92 plies deeper (12.75 against 11.83, 48 replies,
  standard error 0.16). The kept table alone: +0.04.
- **Against the Java engine, 396 games an arm, ours with 1,000,000 positions a move:** 56.9% fresh, 59.5% kept,
  60.1% kept with thinking ahead. Not a measured gain, and no sign of harm.
- **Tried and removed:** thinking ahead with every move scored exactly gained 0.60 plies where the normal search
  gained 0.89. Source in `archive/2026-12-11-ponder-experiment.tar.gz`.
- **A search with a kept table depends on the searches before it.** `tt=0` and `tt=1` are unchanged (270 searches
  identical to the engine before). Use `Computer(keep=False)` or `vs_java.py --no-keep` where that matters.
- **A forced result from an earlier search is proved again** before it is trusted (`Tt::get` in `search.rs`), so the
  quickest win is still what the search finds first.
- **Costs:** one core for up to 30 s of each human move, 96 MB. `--ponder-seconds 0` turns the thinking off.
- **Tests:** 86 Rust and 145 Python tests pass. 28 deliberate breaks, all noticed.
- **The web server was restarted at 01:15 IST** with it. No game was in progress.
- **Source as it was before this work:** `archive/2026-12-10-before-ponder.tar.gz`.

**Open, in the order I would do it:**
1. Play it yourself. Nothing since the fitted table has been played by a person.
2. Search: a fuller capture search at the leaves, which the Java engine has and ours lacks. Test against the Java
   engine at equal depth and at the clock. (Done on 11 Dec, see the next section.)
3. A different form for the evaluation, fitted the same way.
4. Show on the page that the computer thought ahead, and how deep.

## Capture search at the end of the lookahead (11 Dec 2026, 12:30 IST)

`docs/capture-search.md` has the design, every match and the limits. In short:

- **What the computer plays now:** `Weights::PLAYING` is `qs: 9, evade: 2`. At the end of a line of lookahead every
  capture is played out, and a side that would lose on the spot by doing nothing has to look at all its moves, at
  most twice in a line (`Searcher::quiet` and `Searcher::answer` in `rust/src/search.rs`). Until now it was
  `qs: 2, evade: 0`: one capture, then the evaluation.
- **A bug of my own, found while reading the code, is fixed.** The win check at the end of the lookahead called it a
  win when a Master could step onto the enemy arch even if its own Student stood there. It was in the engine since
  the win check was added, so in every game played against the web computer until now. On 1,000 match positions
  the fix changed the move or score in 13 (12 already forced, 1 open). Test:
  `the_win_check_agrees_with_the_move_generator`, 300,000 positions.
- **Three matches against the Java engine, each on openings unused before:**

  | Match | Current ending | New ending | Game for game |
  |---|---|---|---|
  | Both at depth 6, 996 games, best of nine endings | 53.1% | 63.6% | 228 better, 124 worse |
  | Equal thinking time, Java at depth 10, 598 games | 55.3% | 60.4% | 94 better, 59 worse, chance 0.006 |
  | 1.4 s clock, as the web computer plays, 596 games | 51.8% | 55.1% | 88 better, 67 worse, chance 0.11 |

- **How to read that:** the rule fixed before the clock match was "the new ending becomes what the computer plays
  unless it scores below the current one", and it scored above. The gain at the clock alone is not shown (chance
  0.11). It gets smaller as the search gets deeper: 10.5 points, 5.1, 3.3.
- **Where the gain is:** answering a threat. Captures to the end alone added 1.5 points at depth 6, inside the
  noise, which is what the audit had found.
- **The engine at the clock is now about level with the Java engine or a little ahead** in this setup: 320 wins,
  259 losses, 17 draws with the new ending. The last clock figure was 46.4%, with the first fitted table, on other
  openings.
- **Tests:** 93 Rust and 148 Python tests pass on the new default. The rebuilt engine's `weights playing` gives the
  same search as the build the clock match measured on 400 of 400 positions.
- **`rust/target/release/onitama-engine` was rebuilt at 12:24 IST** and is the new engine.
- **Left alone on purpose:** the `--weights` default of `tools/vs_java.py` is still `qs=2` without `evade`, so the
  run scripts under `docs/` play the same games as before. Pass `qs=9 evade=2` for what the computer plays now.
- **Source before this work:** `archive/2026-12-11-before-capture-search.tar.gz`.

- **Deliberate breaks:** 19 ways of breaking the final code in a copy, all 19 noticed by a test
  (`docs/capture-search-run1/breaks.log`). One was noticed only because the test run overflowed its stack.
- **Work table:** saved in `docs/capture-search-run1/work.txt`. The new ending needs 0.97 of the time for the same
  depth and its positions take 0.83 of the time each.
- **Nothing of this work is still running** (12:50 IST).

**The web server is DOWN.** Claude Code stopped it some time between 03:05 and 04:21 IST on 11 Dec because the
machine was short of memory (another job and the clock match were both running). No game was in progress. Start
it with `python3 -m onitama web`. It has never run with the new ending or the arch fix.

**Open, in the order I would do it:**
1. Play it yourself, ideally as blue. Nothing since the fitted table has been played by a person.
2. A different form for the evaluation, fitted the same way. The search side now has what the Java engine has.
3. Show on the page that the computer thought ahead, and how deep.

## Conversion test: winnable endgames against the exact table (11 Dec 2026, 19:40 IST)

The first direct measurement of "never lose a winnable position". Full write-up: `docs/conversion-test.md`.

**What it is.** 3,753 positions with at most 5 pieces where the endgame table says the side to move wins, on
four deals. The computer plays the winning side at 1.4 s a move with the endgame table OFF, the other side
defends from the table, and the table is asked again after every move. Tool: `tools/convert_test.py`
(`tables`, `make`, `run`, `report`), progress reader `tools/convert-progress.sh`, run folder
`docs/convert-run1/` (its `run.sh` has the exact commands).

**Controls.** The engine WITH the table won 1,251 of 1,251, each in exactly the table's number of plies. A
random mover won 0 of 48 on a trial. So the test is sound at both ends.

**Result, search alone.**

| Win in (at the start) | Won |
|---|---|
| 3 to 29 plies | 2,612 of 2,612 |
| 31 to 45 | 568 of 595 = 95.5% |
| 47 to 69 | 240 of 324 = 74.1% |
| 71 or more | 64 of 222 = 28.8% |

- Move by move: 0 of 25,861 moves gave the win away when it was 19 plies off or nearer, 3 of 6,399 at 21 to
  29 (all three at 29), 0.42% at 31 to 45, 3.3% at 47 to 69, 7.0% at 71 or more.
- The search proves the win up to about 19 plies. Past about 30 it never does and the evaluation decides. At
  141 of the 214 moves that threw a win the evaluation rated its own side as better.
- 198 of the 214 losing moves were made with two pieces a side on the board.
- 53 wins became draws by repetition, all from 37 plies or more.
- The overall 92.8% is NOT a rate: the bands were filled evenly on purpose. Read the share inside a band.

**What it means.** Inside the table the goal is met, and it is the table that meets it. The search alone is
reliable to about 29 plies in these endgames. Positions with 6 or more pieces are outside the table and are
NOT measured. My inference is that they are worse, because the search is about four plies shallower there
(14.2 against 17.9 on open positions) and nothing covers the far wins.

**Kept for later work.** `docs/convert-run1/failures.jsonl` has the 269 positions that were not won, each at
the move where it went wrong with the table's move. The four tables are in the scratchpad
(`/tmp/claude-1000/s/560724012794/scratchpad/convert-tables/`) and may be cleaned up. `convert_test.py tables`
builds one again in about 40 seconds.

**Limits.** At most 5 pieces, four deals (two chosen for long wins), a perfect defender, the clock on a shared
machine (load about 3.5), no thinking on the opponent's time, one run, only winning positions, no unit tests
for the tool (the controls are its check). No engine code changed, so the suites were not run again.

**Nothing of this work is still running (19:44 IST).** The web server is still DOWN and stays down until asked
for. The job-board row is closed.

**DONE on 12 Dec 2026, 01:17 IST: the same test one step outside the table.** Write-up: part 2 of
`docs/conversion-test.md`. Folder `docs/convert-run2/` (`report.txt`, `breakdown.py` and `breakdown.txt`,
`failures.jsonl`, `control/`). Positions with 3 pieces a side, refereed by the whole 3-a-side table, played by the
computer as it ships (`--player shipped`: its own table of at most 5 pieces, 1.4 s a move).

- Checks: four tables with 0 mismatches in 1,075,280,850 positions each; control 1,245 of 1,245 won in exactly
  the table's plies; no errors.
- Result: 3,656 of 3,734 positions won (not a rate, the bands are filled evenly). By start distance: 100% at 3
  to 5 plies, 99.8% at 7 to 11, 99.4% at 13 to 19, 99.5% at 21 to 29, 99.1% at 31 to 45, 95.5% at 47 to 69,
  84.6% at 71 or more. Positions that games reached: 1,189 of 1,195.
- Move by move, 6 pieces on the board, engine already running (6,086 moves): 0 of 2,899 gave the win away at 29
  plies or nearer, 0.22% at 31 to 45, 0.63% at 47 to 69, 4.17% at 71 or more. All 73 moves that gave a win away
  were made with 6 pieces and an "open" verdict. With 5 or fewer pieces (49,236 moves from its own table) none
  gave a win away and none was slower.
- TEST FLAW 1: each play-out starts a new engine, and the engine starts its clock before it sets up its 96 MB
  position table (`rust/src/main.rs`, the `go` command: the deadline is taken, then `Tt::kept` allocates). On
  the busy machine 66 first moves with an open result were searched 6 plies or less, and 19 of the 73 wins given
  away happened there, including all 5 that started 29 plies or nearer. The web computer pays this only on the
  first move after the server starts.
- TEST FLAW 2: the 30-move "no progress" rule stopped 4 play-outs that were walking a certain but far table win
  down 2 plies a move. They are counted as not won in the report. They were winning.
- Also seen: when the search finds any forced win it stops, so with the table one capture away it often takes
  a far slower win (1,000 moves, 10 plies slower on average, 74 at most). No win is lost by it.
- The first start of the run hung for three hours on a bare `wait` in `run.sh` (it also waited for the load
  sampler). Fixed, and `tools/convert-progress.sh` now warns when an unfinished run has written nothing for 20
  minutes.
- The session's scratchpad was reported as no longer available right after the run ended, so treat the eight
  tables as gone (I did not look). The four whole tables take about 25 to 40 minutes to build again, the
  four capped ones about 40 seconds each. Keep new tables out of the scratchpad if they are to outlive the
  session.
- The user asked at 00:19 IST on 12 Dec to stop everything once this was done. Nothing was started after the
  write-up. The web server is still down.

**Open, in the order I would do them** (as of 12 Dec. Items 1, 2 and 4 were done on 14 Dec, and the section
below has the list as it stands now.)

1. Engine: set up the position table before the clock starts in `go`, so the first move of a session gets its
   full time (`ponder` was not checked for the same order). Small and certain. It needs the Rust and Python suites and a rebuild.
2. Test tool: warm the engine up before the first timed move, and make the 30-move rule ignore play-outs that
   are inside the player's own table. Then run the 3-a-side test again for a clean figure (about an hour of
   play-outs plus the tables).
3. Shorter wins: let the search go on looking for a nearer win after it has found a far one, inside the time
   it has. It changes no result, only the length of won games, so it is low in value.
4. A different form for the evaluation, fitted the same way. The two failures files
   (`docs/convert-run1/failures.jsonl`, `docs/convert-run2/failures.jsonl`) are a ready test set for the endgame
   part of it. This is what the far wins (47 plies and more) need.
5. Show on the page that the computer thought ahead, and how deep.

## 14 Dec 2026: clock fix, the 3-a-side test again, a richer evaluation (all three done, 16:05 IST)

The user approved the first, second and fourth items of the open list above in one go ("yes for all 3").
Nothing is running. The web server is still down. Suites on the code as it is now: 99 Rust tests (94 in the
library, 2 in the engine binary, 3 in the fitting tool) and 156 Python.

**1. The clock fault is fixed, in two steps, and the second one matters.**
- First fix (13:48 IST): `go` and `ponder` made the 96 MB table of positions before taking the deadline
  (`search::ready_then_deadline`). The search got its full time, but the time to make the table was added to
  the move: 1.53 s for a first move on an idle machine, up to 1.99 s with eight engines at once. That is past
  the 1.5 s a move may take. I only saw it in the fourth conversion run (258 of 666 first moves over 1.6 s).
- Second fix (16:00 IST): the table is made when the engine is set up, by every command that used to drop it
  (`fresh_kept` in `rust/src/main.rs`: `weights`, `pst`, `table load`, `table build`, `table off`). Measured:
  first move 1.41 s alone and 1.40 s with eight at once. `ready_then_deadline` stays as the fallback.
- The fault was wider than the 12 Dec note says: the table was dropped by each of those commands, so the first
  move after a new deal's endgame table was loaded paid it too, not only the first move of a session.
- Tests: `the_clock_starts_only_when_the_setup_is_done` (library), and two in the engine binary
  (`rust/src/main.rs`): every setup command leaves the table ready, and a change of setup gives an empty one.
  Nine deliberate breaks, one at each place: all caught.
- The engine searches 55 positions exactly as the first fix's build did, with the table kept or not.
- NOT done: the conversion test has not been run with the second fix. The web server has not been started
  with either fix, so nobody has played a game with them.

**2. The test tool is fixed and the 3-a-side test was run again** (`docs/convert-run3`, 13:51 to 14:35 IST).
The write-up is part 3 of `docs/conversion-test.md`.
- The stopping rule is `Progress` in `tools/convert_test.py`: the 30 moves count from the last time the win
  got nearer or moved away. `tests/test_convert_rule.py` has 8 tests. Five deliberate breaks: four caught at
  once, the fifth after `test_getting_nearer_starts_the_count_again` was added.
- The test still starts a new engine for every position (only the control reuses one, `--reuse-player`).
- Checks: eight tables with 0 mismatches; control 1,245 of 1,245 won in exactly the table's plies; no errors.
- Result: 3,708 of 3,734 won. 2,246 of 2,246 up to 29 plies, 99.7% at 31 to 45, 98.9% at 47 to 69, 93.1% at 71
  or more. Positions that games reached: 1,193 of 1,195. First moves cut short: 0, where run 2 had 66. The four
  play-outs the old rule stopped were all won when played to the end.
- Against run 2 position by position: only there 7, only here 59. Of the 59, 21 had a first move cut short
  there and 4 were stopped by the old rule. The other 34 against 7 are NOT the fixes: the machine was quieter
  and every open move got about two plies deeper (18.0 against 16.0). Far wins depend on how much time the
  machine really gives the search.
- One disturbance, mine: a fit ran beside the first 17 to 25 seconds of the play-outs (at most the first 111
  positions of the Horse deal, none lost). A script had put it to sleep, but when the shell that started the
  script ended, the kernel woke the stopped process (its process group lost its parent). Start any script that
  stops its children with `setsid`, and send the stop again on every round.
- The eight tables are in `data/tables` (5.5 GB), so the test can be run again without building them.
  `tools/convert_breakdown.py DIR [--against OTHER]` makes the breakdown, and `tools/convert_test.py run --pst
  FILE` plays with another evaluation table.

**3. A richer evaluation was tried and did not help. Its code is out of the engine again.**
The write-up is the "Third round" section of `docs/evaluation-table.md`. Runs: `docs/pst-run5`,
`docs/convert-run4`.
- What it was: every piece scored also by the offset from it to the enemy Master, with extras for the cards
  each side holds, and a Student by the offset to its own Master. 2,871 new numbers, fitted on the same 200,000
  games.
- The fit liked them: loss on the games left out 0.49329 without, 0.48374 at best with them. `base` (the fit
  without them) gave exactly the built-in table again.
- The matches did not: against the Java engine at depth 6, 996 games each, `base` 65.7% and the four new tables
  64.1% to 65.4%, game for game a chance of 0.3 to 0.8. The rule written beforehand
  (`docs/pst-run5/deep.sh`) ended the round there, so the depth 10 and clock matches were not played.
- Far wins did not either (`docs/convert-run4`, part 4 of `docs/conversion-test.md`): both tables side by side
  on the 3,734 positions. On the 795 with the win 47 plies or more away: built-in 761, new 766, only one or
  the other 8 and 13, chance 0.38, where the test fixed beforehand asked for below 0.05.
- So `rust/src/pst.rs` and `rust/src/tune.rs` are back to what they were. The source with the new numbers is
  `archive/2026-12-14-relative-numbers.tar.gz`. The binaries that read the tables of `docs/pst-run5` are in
  `docs/pst-run5/bin/` and `docs/convert-run4/bin/`.
- Kept from the round: `FLAGS` and `Args::flag` in `rust/src/bin/tune.rs` with three tests (two fits failed
  and one ran mislabelled because I had not registered the new on/off options), `tools/fit-progress.sh`,
  `tools/pair_matches.py` (game for game between two matches, checked against round 2's recorded figures).
- My reading, not tested: the new numbers learned what the search already sees (a piece next to the Master, a
  card that reaches it). The fit values a position as it stands, and the engine only asks the evaluation about
  the quiet positions at the end of its search. More numbers on the same data are not the next step.

**The Java engine has to be compiled again.** It lived in the session's scratchpad, which went away twice
today. The recipe is in `docs/SITUATION.md` ("Where things are"). `tools/vs_java.py` has no default for
`--classes` any more: pass it or set `ONITAMA_JAVA_CLASSES`. The scripts in `docs/pst-run5` name a scratchpad
path that no longer exists. Anything a later step needs must not live in the scratchpad.

**Open, in the order I would do them**

1. Search depth in the same time. It is the one lever both goals respond to: the Java engine gets about a ply
   more in the same time (the audit), and two plies more went with half as many far wins given away (parts 3
   and 4 of the conversion test, an observation between runs and not an experiment). What to try is not
   chosen yet, and each change needs a match against the Java engine.
2. The whole 3-a-side endgame table per deal in place of the capped one. It would end every failure the
   conversion test found with 6 pieces, for certain. Cost: 1.17 GB of memory and about 5 minutes to build for
   each new deal, against 0.21 GB and 40 seconds now.
3. If the evaluation is taken up again: fit it on the positions the search really evaluates, or on games played
   deeper. That is an idea, not a tested result.
4. Shorter wins: let the search look for a nearer win after it has found a far one. It changes no result.
5. Show on the page that the computer thought ahead, and how deep.
6. Still not measured: positions with 7 or more pieces, and the conversion test with the second clock fix.

## 15 Dec 2026, 02:30 IST: the web computer searches with 6 threads (NOT committed)

Run 1 passed all four marks fixed before it: `docs/threads.md`. `playing_threads()` in `onitama/computer.py` gives
6, or two fewer than the machine has, and `onitama/server.py` passes it on (`--threads` overrides). `Computer`
itself, tests and tools stay on 1 thread so that they repeat, so **a measurement of what really plays needs
`--search threads=6`**. 104 Rust and 159 Python tests pass.

- Not measured: the deal table's build time on an idle machine while 6 threads ponder, a run against the Java
  engine with the table and pondering on, and anything against people.
- Jobs of another project ran from 21:30 to 22:40 IST during run 1, against its own rule. The verdict holds without
  those games (`docs/threads.md`).
- New tools: `tools/versus.py` (our engine against itself at the clock), `tools/threads-progress.sh`, and `--search`
  and `--from-plies` in `tools/convert_test.py`.
- Next idea, not started: the position cap often ends a move before the 1.4 s clock does. Raising it needs its own
  match.

## Git (14 Dec 2026)

Public at github.com/Dheirav/OnitamaBot, branch `main`. CI builds the engine and runs both test suites.

`.gitignore` keeps these on the local disk only: `data/`, built binaries, the raw `games-*.jsonl` and
`results-*.jsonl` of the runs, the artwork in `onitama/web/img/` (**it must never be committed**: it is the
publisher's), `DESIGN.md`, `PRODUCT.md`, `games/` and `.impeccable/`. A fresh clone therefore has a plain board
and cannot redo the game-for-game comparisons of past matches. Earlier history is only in `archive/`.
