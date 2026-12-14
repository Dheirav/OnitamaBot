"""Does the computer win the positions it can win? Measured against the endgame table, which is exact.

The goal for the computer is "never lose a winnable position". Matches cannot measure that, because nobody knows
which positions in a match were winnable. The endgame table does know, for every position with at most 3 pieces a
side and 5 in all: it says who wins and in how many plies, and it was checked position by position when it was built.
So this takes positions the table calls won for the side to move, lets the computer play that side as the web
computer searches (1.4 s a move, no endgame table of its own), and has the other side defended perfectly from the
table. The computer either wins or it does not, and when it does not there is a position to look at.

    python3 tools/convert_test.py make   --dir DIR --tables TDIR --deal Tiger,Ox,Crane,Monkey,Dragon [--deal ...]
    python3 tools/convert_test.py run    --dir DIR --tables TDIR [--deal Tiger,Ox,Crane,Monkey,Dragon --name first] [--shard 0/4]
    python3 tools/convert_test.py report --dir DIR
    (`tables` builds the tables alone and `merge` joins positions made by one `make` a deal, see docs/convert-run1/run.sh)

`make` builds the table for each deal if TDIR does not have it (about a minute and 0.21 GB each) and writes
DIR/positions.jsonl from two sources:
  * `uniform`: positions drawn at random from everything the table covers, the same number for each band of
    distance to the win. Deep wins are rare among random positions, and they are the ones a search cannot see, so
    without the bands the test would be nearly all wins in three plies.
  * `game`: the first position inside the table in games the engine plays against itself on that deal from random
    openings. These are positions a real game arrives at, in whatever mix of distances games produce.
Wins in one ply are left out of both: the search finds them by rule.

`run` plays each position out. After every move of the computer the table is asked again:
  * `converted`    the computer won
  * `thrown_draw`  its move left a position the table calls drawn
  * `thrown_loss`  its move left a position the table calls lost for it
  * `repetition`   the game was drawn by a third repetition while the table still called it won
  * `no_progress`  still won, but in 30 of the computer's moves in a row the win neither got nearer than it had been
                   nor moved away (the test's own stopping rule, see `Progress`)
  * `cap`          still won, and still not finished after max(150, 3 x the distance) plies, a cap that grows when
                   the distance jumps and never passes HARD_CAP
The defender plays the move that loses latest, or one that completes a third repetition when there is one. A move
that keeps the win but makes it longer than the table's is counted as `slower`, which is not an error by itself.

Two controls say whether the test can be trusted: `--player table` gives the computer the table, and it must then
win every position in exactly the table's number of plies; `--player random` moves at random and should fail often.

One step outside the computer's own table (docs/convert-run2): `--referee-total 6` referees with the whole
3-a-side table (1.17 GB a deal, about 6 minutes to build), `make --pieces 6` keeps only positions with 3 pieces a
side, and `run --player shipped` gives the computer the table it has on the web board (3 a side, at most 5 in all).
Those are the first positions the web computer has no table for. `run --workers N` plays N positions at a time
against one referee, because a referee for each process would need 1.17 GB each.

Limits: endgames only, on the deals given. Nothing here says anything about the opening or the middle game. The
computer does not think on the opponent's time here, as it does on the web board, so the web computer is a little
stronger than what is measured. The clock decides how far a search gets, so a busy machine lowers the result.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import subprocess
import sys
import threading
import time
import traceback
from collections import Counter, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from onitama.cards import BLUE, COLOR_NAMES, RED  # noqa: E402
from onitama.computer import DEFAULT_PST, Computer  # noqa: E402
from onitama.engine import Game, Move, Piece, State, apply_move  # noqa: E402
from onitama.rustengine import RustEngine, state_text  # noqa: E402

# Bands of distance to the win, in plies. A win for the side to move is always an odd number of plies away.
BANDS = [(3, 5), (7, 11), (13, 19), (21, 29), (31, 45), (47, 69), (71, 255)]
# The test's own stopping rule: this many moves of the computer in a row without the win getting nearer than it has
# been. A real game has no such rule, but a side that is no nearer after 60 plies is not converting, and without it a
# position the computer cannot win would be played for hundreds of plies at 1.4 s a move.
NO_PROGRESS = 30
HARD_CAP = 1000  # plies. No forced win in these tables is longer than 141, so this only ends a play-out going in circles.


class Progress:
    """Is a play-out still getting somewhere?

    `since` counts the player's moves since the win was last nearer than it had been on this approach, and at
    NO_PROGRESS the play-out is stopped. An approach starts again when a move of the player's leaves the win further
    off than it was before that move. With its own table the computer sometimes swaps a near win for a far one that
    is certain and then walks that one down 2 plies a move. The first form of this rule measured against the
    nearest the win had ever been, and it stopped four such play-outs of docs/convert-run2 although they were
    being won (docs/conversion-test.md, part 2).

    A player that swaps wins for ever would never be stopped by that, so there is also a cap on the plies: three
    times the distance, as before, counted again from each such swap, and never above HARD_CAP."""

    def __init__(self, d: int):
        self.nearest, self.since, self.rises = d, 0, 0
        self.cap = max(150, 3 * d)

    def after(self, before: int, now: int, plies: int) -> str | None:
        """`before` and `now` are the distance to the win at the player's last turn and at this one, `plies` the
        length of the play-out so far. Returns the outcome if the play-out has to stop here."""
        if now > before:
            self.nearest, self.since, self.rises = now, 0, self.rises + 1
            self.cap = min(HARD_CAP, max(self.cap, plies + 3 * now))
        elif now < self.nearest:
            self.nearest, self.since = now, 0
        else:
            self.since += 1
        if self.since >= NO_PROGRESS:
            return "no_progress"
        return "cap" if plies >= self.cap else None
TABLE_K, TABLE_MAX_TOTAL = 3, 5


def band_of(d: int) -> str:
    for lo, hi in BANDS:
        if lo <= d <= hi:
            return f"{lo}-{hi}" if hi < 255 else f"{lo}+"
    return "1"


def parse_state(text: str) -> State:
    """The reverse of `state_text`: `board25 red,hand blue,hand spare turn`."""
    board, red, blue, spare, turn = text.split()
    pieces = frozenset(Piece(RED if ch in "rR" else BLUE, ch.isupper(), i % 5, i // 5)
                       for i, ch in enumerate(board) if ch != ".")
    return State(pieces, (frozenset(red.split(",")), frozenset(blue.split(","))), spare, list(COLOR_NAMES).index(turn))


def deal_key(deal: list[str]) -> str:
    return "-".join(sorted(deal))  # one table covers every way of dealing the same five cards


def table_file(tables: Path, deal: list[str], max_total: int = TABLE_MAX_TOTAL) -> Path:
    return tables / f"k{TABLE_K}-max{max_total}-{deal_key(deal)}.bin"


def ensure_table(tables: Path, deal: list[str], max_total: int = TABLE_MAX_TOTAL) -> Path:
    f = table_file(tables, deal, max_total)
    if not f.exists():
        tables.mkdir(parents=True, exist_ok=True)
        size = "about a minute, 0.21 GB" if max_total < 2 * TABLE_K else "about 6 minutes, 1.17 GB"
        print(f"building the table for {', '.join(deal)}, at most {max_total} pieces in all ({size}) ...", flush=True)
        part = f.with_suffix(".part")  # so a build that is stopped half way never leaves a file that looks whole
        # ONITAMA_BUILD_TABLE, like ONITAMA_ENGINE, lets a long run keep its own copy while the source is rebuilt.
        builder = os.environ.get("ONITAMA_BUILD_TABLE") or str(ROOT / "rust/target/release/build_table")
        out = subprocess.run([builder, str(TABLE_K), ",".join(deal), "--max-total",
                              str(max_total), "--verify", "--save", str(part)], capture_output=True, text=True)
        if out.returncode != 0 or not part.exists():
            raise SystemExit(f"the table did not build:\n{out.stdout[-800:]}\n{out.stderr[-800:]}")
        for line in out.stdout.splitlines():
            if any(word in line.lower() for word in ("verif", "mismatch", "longest", "draw", "total")):
                print("   " + line.strip(), flush=True)
        if not any("RESULT verify" in line and ", 0 mismatches" in line for line in out.stdout.splitlines()):
            part.unlink()
            raise SystemExit(f"the table for {', '.join(deal)} did not pass its own check:\n{out.stdout[-800:]}")
        part.rename(f)
    return f


class Referee:
    """The table, asked through an engine process that has it loaded."""

    def __init__(self, file: Path):
        self.e = RustEngine()
        self.e.load_table(file)
        self.lock = threading.Lock()  # a question is two messages to the engine, and several play-outs may share it

    def value_of_text(self, text: str) -> tuple[str, int] | None:
        """("win", d) or ("loss", d) for the side to move, ("draw", 0), or None for a position outside the table."""
        with self.lock:
            self.e.call("setpos " + text)
            w = self.e.probe().split()
        return None if w[0] == "none" else (w[0], int(w[1]) if len(w) > 1 else 0)

    def value(self, state: State) -> tuple[str, int] | None:
        return self.value_of_text(state_text(state))

    def close(self) -> None:
        self.e.close()


def best_defence(referee: Referee, game: Game) -> Move:
    """For the side to move in a position the table calls lost: a move that draws at once by repetition if there is
    one, as any opponent would take it, and otherwise the move after which the loss is furthest away."""
    best, best_key = None, None
    for m in game.legal_moves():
        child, winner = apply_move(game.state, m)
        if winner is not None:
            key = (3, 0)
        elif game.seen[child] + 1 >= game.repetition_limit:
            key = (2, 0)
        else:
            kind, d = referee.value(child)
            key = {"win": (0, d), "draw": (2, 0), "loss": (3, -d)}[kind]
        if best_key is None or key > best_key:
            best, best_key = m, key
    return best


def table_move(referee: Referee, game: Game) -> tuple[Move, int]:
    """For the side to move in a position the table calls won: a move that wins soonest, and in how many plies."""
    best, best_d = None, None
    for m in game.legal_moves():
        child, winner = apply_move(game.state, m)
        if winner is not None:
            return m, 1
        kind, d = referee.value(child)
        if kind == "loss" and (best_d is None or d + 1 < best_d):
            best, best_d = m, d + 1
    return best, best_d


# ---- make ----

def random_position(rng: random.Random, deal: list[str], max_total: int = TABLE_MAX_TOTAL, pieces: int | None = None) -> str:
    """One position drawn evenly from every placement of up to 3 pieces a side and `max_total` in all (or exactly
    `pieces` in all), any dealing of the five cards, either side to move. Some are finished games or cannot be
    reached. The table turns those away."""
    classes = [(a, b) for a in (1, 2, 3) for b in (1, 2, 3) if a + b <= max_total and pieces in (None, a + b)]
    weights = [math.comb(25, a) * math.comb(25 - a, b) * a * b for a, b in classes]  # squares, then which is the Master
    a, b = rng.choices(classes, weights)[0]
    squares = rng.sample(range(25), a + b)
    board = ["."] * 25
    for j, sq in enumerate(squares[:a]):
        board[sq] = "R" if j == 0 else "r"
    for j, sq in enumerate(squares[a:]):
        board[sq] = "B" if j == 0 else "b"
    cards = list(deal)
    rng.shuffle(cards)
    return f"{''.join(board)} {','.join(sorted(cards[:2]))} {','.join(sorted(cards[2:4]))} {cards[4]} {rng.choice(COLOR_NAMES)}"


def uniform_positions(referee: Referee, deal: list[str], per_band: int, seed: int, max_tries: int,
                      max_total: int = TABLE_MAX_TOTAL, pieces: int | None = None):
    rng = random.Random(f"uniform:{seed}:{deal_key(deal)}")
    kept: dict[str, list[tuple[str, int]]] = {band_of(lo): [] for lo, _ in BANDS}
    seen, tally, tries = set(), Counter(), 0
    while tries < max_tries and any(len(v) < per_band for v in kept.values()):
        tries += 1
        if tries % 100_000 == 0:
            print(f"   {tries:,} random positions drawn, bands hold " + " ".join(str(len(v)) for v in kept.values()), flush=True)
        text = random_position(rng, deal, max_total, pieces)
        v = referee.value_of_text(text)
        if v is None:
            tally["not a position"] += 1
            continue
        kind, d = v
        tally[kind if kind != "win" else f"win {band_of(d)}"] += 1
        if kind == "win" and d >= 3 and text not in seen and len(kept[band_of(d)]) < per_band:
            seen.add(text)
            kept[band_of(d)].append((text, d))
    return kept, tally, tries


def in_table(state: State, max_total: int = TABLE_MAX_TOTAL) -> bool:
    red = sum(p.owner == RED for p in state.pieces)
    blue = len(state.pieces) - red
    return red <= TABLE_K and blue <= TABLE_K and red + blue <= max_total


def game_positions(referee: Referee, deal: list[str], games: int, seed: int, nodes: int,
                   max_total: int = TABLE_MAX_TOTAL, pieces: int | None = None):
    """Where games on this deal enter the table: the engine against itself from a few random plies, a small fixed
    number of positions a move so the games are the same on any machine."""
    e = RustEngine()
    e.use_playing_strength()
    e.set_weights(tt=1)
    e.use_pst("built-in")
    out, seen, tally = [], set(), Counter()
    for g in range(games):
        rng = random.Random(f"game:{seed}:{deal_key(deal)}:{g}")
        cards = list(deal)
        rng.shuffle(cards)
        game = Game.from_cards(cards[:2], cards[2:4], cards[4])
        opening = rng.randrange(2, 9)
        while not game.over and game.plies < 150 and not in_table(game.state, max_total):
            if game.plies < opening:
                move = rng.choice(game.legal_moves())
            else:
                e.set_position(game.state)
                move = e.go(nodes).move
            game.play(move)
        if game.over or not in_table(game.state, max_total):
            tally["ended before the table"] += 1
            continue
        if pieces is not None and len(game.state.pieces) != pieces:
            tally[f"entered the table with {len(game.state.pieces)} pieces"] += 1
            continue
        kind, d = referee.value(game.state)
        if kind == "draw":
            tally["entered drawn"] += 1
            continue
        if kind == "loss":
            # The side to move is the one that loses, so the test starts after its best defence.
            game.play(best_defence(referee, game))
            if game.over:
                tally["drawn by repetition at entry"] += 1
                continue
            if pieces is not None and len(game.state.pieces) != pieces:
                tally["the defence captured at entry"] += 1
                continue
            kind, d = referee.value(game.state)
        if d < 3:
            tally["entered with a win in 1"] += 1
            continue
        text = state_text(game.state)
        if text in seen:
            tally["same position again"] += 1
            continue
        seen.add(text)
        tally[f"win {band_of(d)}"] += 1
        out.append((text, d))
    e.close()
    return out, tally


def make(args) -> None:
    d = Path(args.dir)
    d.mkdir(parents=True, exist_ok=True)
    rows, notes = [], []
    for deal_text in args.deal:
        deal = deal_text.split(",")
        assert len(deal) == 5, deal_text
        referee = Referee(ensure_table(Path(args.tables), deal, args.referee_total))
        print(f"{deal_text}: drawing positions", flush=True)
        kept, tally, tries = uniform_positions(referee, deal, args.per_band, args.seed, args.max_tries,
                                               args.referee_total, args.pieces)
        notes.append(f"{deal_text}: {tries:,} random positions drawn: "
                     + ", ".join(f"{k} {v / tries:.2%}" for k, v in sorted(tally.items())))
        mine = [{"deal": deal_text, "source": "uniform", "band": band, "state": text, "d": dist}
                for band, items in kept.items() for text, dist in items]
        print(f"{deal_text}: playing {args.games} games to the table", flush=True)
        games, gtally = game_positions(referee, deal, args.games, args.seed, args.game_nodes, args.referee_total, args.pieces)
        notes.append(f"{deal_text}: {args.games} games: " + ", ".join(f"{k} {v}" for k, v in sorted(gtally.items())))
        mine += [{"deal": deal_text, "source": "game", "band": band_of(dist), "state": text, "d": dist} for text, dist in games]
        random.Random(f"order:{args.seed}:{deal_text}").shuffle(mine)  # so every shard gets every band
        rows += mine
        referee.close()
    for i, r in enumerate(rows):
        r["id"] = i
    (d / "positions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (d / "make.txt").write_text("\n".join(notes) + "\n")
    print("\n".join(notes))
    count = Counter((r["deal"], r["source"], r["band"]) for r in rows)
    for key in sorted(count):
        print(f"  {key[0]:<34} {key[1]:<8} win in {key[2]:<6} {count[key]:>4}")
    print(f"{len(rows)} positions in {d / 'positions.jsonl'}")


def tables(args) -> None:
    for deal_text in args.deal:
        print(ensure_table(Path(args.tables), deal_text.split(","), args.referee_total), flush=True)


def merge(args) -> None:
    """One positions.jsonl from several made apart, so that each deal can be made by its own process."""
    d = Path(args.dir)
    rows, notes = [], ""
    for part in args.parts:
        rows += [json.loads(line) for line in (Path(part) / "positions.jsonl").read_text().splitlines()]
        notes += (Path(part) / "make.txt").read_text()
    for i, r in enumerate(rows):
        r["id"] = i
    (d / "make.txt").write_text(notes)
    (d / "positions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"{len(rows)} positions in {d / 'positions.jsonl'}")


# ---- run ----

class RandomPlayer:
    def __init__(self, seed):
        self.rng = random.Random(seed)

    def choose(self, game: Game):
        return self.rng.choice(game.legal_moves()), {"depth": 0, "positions": 0, "seconds": 0.0, "score": 0, "verdict": "open"}

    def close(self):
        pass


def play_out(pos: dict, referee: Referee, player) -> dict:
    game = Game(parse_state(pos["state"]))
    me, d = game.state.turn, pos["d"]
    steps, outcome, fail, began = [], None, None, time.perf_counter()
    progress = Progress(d)
    while outcome is None:
        before = state_text(game.state)
        move, info = player.choose(game)
        step = {"d": d, "pieces": len(game.state.pieces), "move": str(move), "depth": info["depth"], "positions": info["positions"],
                "seconds": info["seconds"], "score": info["score"], "verdict": info["verdict"]}
        steps.append(step)
        best, best_d = table_move(referee, game)
        game.play(move)
        if game.winner is not None:
            assert game.winner == me, "the side the table calls won cannot lose by its own move"
            step["after"], outcome = "won", "converted"
            break
        if not game.draw:
            kind, after = referee.value(game.state)
            step["after"] = f"{kind} {after}".strip()
        if game.draw or kind != "loss":
            outcome = "repetition" if game.draw else ("thrown_draw" if kind == "draw" else "thrown_loss")
            step.setdefault("after", "third repetition")
            fail = {"state": before, "move": str(move), "d": d, "after": step["after"], "table_move": str(best), "by": "computer"}
            break
        if after > d - 1:
            step["slower"] = after - (d - 1)
        game.play(best_defence(referee, game))
        if game.draw:
            # The defender could complete a third repetition, which the computer's last move allowed.
            outcome = "repetition"
            fail = {"state": before, "move": str(move), "d": d, "after": "the defender repeats a third time",
                    "table_move": str(best), "by": "defender"}
            break
        was = d
        kind, d = referee.value(game.state)
        assert kind == "win", "after the best defence the table still calls it won"
        outcome = progress.after(was, d, game.plies)
        if outcome:
            fail = {"state": state_text(game.state), "move": "", "d": d, "table_move": "", "by": "computer",
                    "after": f"still won after {game.plies} plies, no nearer than a win in {progress.nearest} "
                             f"since the win last moved away ({progress.rises} times)"}
    return {"id": pos["id"], "deal": pos["deal"], "source": pos["source"], "band": pos["band"], "d0": pos["d"],
            "outcome": outcome, "plies": game.plies, "seconds": round(time.perf_counter() - began, 2),
            "start": pos["state"], "fail": fail, "steps": steps}


def run(args) -> None:
    d = Path(args.dir)
    i, n = (int(x) for x in args.shard.split("/"))
    positions = [json.loads(line) for line in (d / "positions.jsonl").read_text().splitlines()]
    mine = sorted((p for p in positions if p["id"] % n == i and args.deal in (None, p["deal"])),
                  key=lambda p: (p["deal"], p["id"]))
    if args.limit:
        mine = mine[:args.limit]
    name = args.name or str(i)
    out = d / f"results-{name}.jsonl"
    done = {json.loads(line)["id"] for line in out.read_text().splitlines()} if out.exists() else set()
    (d / "started").touch(exist_ok=True)
    mine = [p for p in mine if p["d"] >= args.from_plies]
    tables_dir = Path(args.tables)
    search = {k: int(v) for k, v in (kv.split("=") for kv in args.search.split())}
    deals = list(dict.fromkeys(p["deal"] for p in mine))
    (d / "workers").write_text(f"{args.workers}\n")  # the progress reader divides the work left by this
    write, errors = threading.Lock(), []
    with out.open("a") as f:
        for deal_text in deals:
            todo = deque(p for p in mine if p["deal"] == deal_text and p["id"] not in done)
            if not todo:
                continue
            deal = deal_text.split(",")
            file = table_file(tables_dir, deal, args.referee_total)
            referee = Referee(file)
            own = ensure_table(tables_dir, deal) if args.player == "shipped" else None

            def new_player(pos: dict):
                if args.player == "computer":
                    # As the web computer searches, but with no endgame table of its own and no thinking on the
                    # opponent's time.
                    return Computer(table_k=0, ponder_ms=0, max_ms=args.max_ms, pst=args.pst, search=search)
                if args.player == "shipped":
                    # As the web computer plays: with its own table (3 a side, at most 5 in all), from the file the
                    # test built, which is the table it builds for itself when a game starts.
                    return Computer(table=own, ponder_ms=0, max_ms=args.max_ms, pst=args.pst, search=search)
                if args.player == "table":
                    return Computer(table=file, ponder_ms=0, max_ms=args.max_ms, pst=args.pst)
                return RandomPlayer(f"random:{pos['id']}")

            def work() -> None:
                kept = None
                try:
                    while not errors:
                        with write:
                            if not todo:
                                break
                            pos = todo.popleft()
                        began = time.perf_counter()
                        # A new engine for every position, so no position profits from what another left in its table
                        # of positions. `--reuse-player` is for the control with the 1.17 GB table, which is slow to load.
                        player = kept or new_player(pos)
                        try:
                            row = play_out(pos, referee, player)
                        finally:
                            if args.reuse_player:
                                kept = player
                            else:
                                player.close()
                        row["player"], row["wall"] = args.player, round(time.perf_counter() - began, 2)
                        if args.pst != DEFAULT_PST:
                            row["pst"] = args.pst  # only when it is not the engine's own, so older rows read the same
                        if search:
                            row["search"] = search
                        with write:
                            f.write(json.dumps(row) + "\n")
                            f.flush()
                except BaseException:  # noqa: BLE001  a play-out that dies must stop the run, not shrink it quietly
                    errors.append(traceback.format_exc())
                finally:
                    if kept:
                        kept.close()

            threads = [threading.Thread(target=work) for _ in range(args.workers)]
            for th in threads:
                th.start()
            for th in threads:
                th.join()
            referee.close()
            if errors:
                raise SystemExit("a play-out failed, the run is not complete:\n" + errors[0])
    (d / f"DONE-{name}").touch()


# ---- report ----

def wilson(k: int, n: int) -> tuple[float, float]:
    """A 95% range for a share of k in n, which behaves at 0 and at n where the usual one does not."""
    if n == 0:
        return 0.0, 1.0
    z, p = 1.96, k / n
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, mid - half), min(1.0, mid + half)


def report(args) -> None:
    d = Path(args.dir)
    rows = [json.loads(line) for f in sorted(d.glob("results-*.jsonl")) for line in f.read_text().splitlines()]
    total = len((d / "positions.jsonl").read_text().splitlines())
    print(f"{len(rows)} of {total} positions played out"
          + "".join(f", player: {p}" for p in sorted({r["player"] for r in rows if "player" in r})))
    if not rows:
        return

    def line(label: str, rs: list[dict]) -> str:
        n = len(rs)
        won = sum(r["outcome"] == "converted" for r in rs)
        lo, hi = wilson(won, n)
        kinds = Counter(r["outcome"] for r in rs if r["outcome"] != "converted")
        moves = sum(len(r["steps"]) for r in rs)
        slower = sum("slower" in s for r in rs for s in r["steps"])
        exact = sum(r["outcome"] == "converted" and r["plies"] == r["d0"] for r in rs)
        return (f"  {label:<46} {n:>4}  won {won:>4} = {won / n:>6.1%} (95% range {lo:.1%} to {hi:.1%})  "
                f"quickest win {exact:>4}  moves {moves:>5}, slower {slower:>4}"
                + ("  NOT WON: " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())) if kinds else ""))

    print(line("all positions", rows))
    for deal in sorted({r["deal"] for r in rows}):
        dr = [r for r in rows if r["deal"] == deal]
        print(f"\n{deal}")
        for source in ("game", "uniform"):
            sr = [r for r in dr if r["source"] == source]
            if not sr:
                continue
            print(line(f"{source}, all", sr))
            for lo, hi in BANDS:
                br = [r for r in sr if r["band"] == band_of(lo)]
                if br:
                    print(line(f"{source}, win in {band_of(lo)} plies", br))
    # The deals pooled. The share over all positions means little, because the bands were filled evenly on
    # purpose, while far wins are rare in play. The share inside a band is the number to read.
    print("\nall deals together, by how far the win was at the start")
    for lo, hi in BANDS:
        br = [r for r in rows if r["band"] == band_of(lo)]
        if br:
            print(line(f"win in {band_of(lo)} plies", br))

    # One row for each of the player's moves, by how far the win was when it moved. A play-out that starts far
    # away passes through every nearer distance on its way, so this has more to go on than the starts alone.
    steps = [s for r in rows for s in r["steps"]]
    if args.min_pieces:
        # With its own table the player cannot go wrong once a capture has taken the game into it, so only the moves
        # made before that say anything about its search.
        steps = [s for s in steps if s.get("pieces", 99) >= args.min_pieces]
        print(f"\nfrom here on only the {len(steps)} moves made with {args.min_pieces} or more pieces on the board")
    print("\nthe player's moves, by how far the win was when it moved")
    print("  distance   moves   gave the win away    made it slower    its search had proved the win")
    for lo, hi in [(1, 1)] + BANDS:
        ms = [s for s in steps if lo <= s["d"] <= hi]
        if not ms:
            continue
        gave = sum(s["after"].split()[0] in ("win", "draw") for s in ms)
        slow = sum("slower" in s for s in ms)
        seen = sum(s["verdict"] == "win" for s in ms)
        print(f"  {band_of(lo) if lo > 1 else '1':<8} {len(ms):>7}   {gave:>5} = {gave / len(ms):>7.3%}   "
              f"{slow:>5} = {slow / len(ms):>6.2%}   {seen:>6} = {seen / len(ms):>6.1%}")
    gave_at = sorted(r["fail"]["d"] for r in rows if r["outcome"] in ("thrown_draw", "thrown_loss"))
    if gave_at:
        print(f"  the nearest win that was given away was {gave_at[0]} plies off; half of them were {gave_at[len(gave_at) // 2]} or more")

    timed = [s for s in steps if s["positions"]]
    if timed:
        hard = [s for s in timed if s["verdict"] == "open"]
        print(f"\nthe computer's moves: {len(timed)}, mean {sum(s['seconds'] for s in timed) / len(timed):.2f} s, "
              f"longest {max(s['seconds'] for s in timed):.2f} s, mean depth {sum(s['depth'] for s in timed) / len(timed):.1f}")
        print(f"  of them {len(hard)} where its own search did not see a forced result"
              + (f": mean {sum(s['seconds'] for s in hard) / len(hard):.2f} s, mean depth {sum(s['depth'] for s in hard) / len(hard):.1f}" if hard else ""))
    thrown = sum(r["outcome"] in ("thrown_draw", "thrown_loss") for r in rows)
    if steps:
        print(f"moves that gave the win away outright: {thrown} of {len(steps)} = {thrown / len(steps):.3%}")
    fails = [r for r in rows if r["outcome"] != "converted"]
    if fails and args.show:
        print(f"\nnot won ({len(fails)}), first {min(args.show, len(fails))}:")
        for r in fails[:args.show]:
            f = r["fail"]
            print(f"  id {r['id']} {r['source']} win in {r['d0']}: {r['outcome']} after {r['plies']} plies")
            print(f"      at  {f['state']}   (win in {f['d']})")
            print(f"      it played {f['move'] or '-'}, the table plays {f['table_move'] or '-'}; after: {f['after']}")
    if args.failures:
        # Every position that was not won, at the move where it went wrong: the set to try an engine change on.
        with open(args.failures, "w", encoding="utf8") as out:
            for r in fails:
                out.write(json.dumps({"id": r["id"], "deal": r["deal"], "source": r["source"], "d0": r["d0"],
                                      "outcome": r["outcome"], "plies": r["plies"], **r["fail"]}) + "\n")
        print(f"\n{len(fails)} positions that were not won written to {args.failures}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--dir", required=True)
    m.add_argument("--tables", required=True, help="where the endgame tables are kept, 0.21 GB each")
    m.add_argument("--deal", action="append", required=True, help="five cards separated by commas; may be given more than once")
    m.add_argument("--per-band", type=int, default=60, help="uniform positions for each band of distance")
    m.add_argument("--games", type=int, default=300, help="self-play games to take entry positions from")
    m.add_argument("--game-nodes", type=int, default=30_000, help="positions a move in those games")
    m.add_argument("--max-tries", type=int, default=400_000, help="random positions drawn at most, for each deal")
    m.add_argument("--seed", type=int, default=1)
    m.add_argument("--referee-total", type=int, default=TABLE_MAX_TOTAL, help="pieces in all in the referee's table: 5, or 6 for the whole 3-a-side table")
    m.add_argument("--pieces", type=int, default=None, help="keep only positions with exactly this many pieces")
    m.set_defaults(func=make)
    tb = sub.add_parser("tables", help="build the tables that are missing, one after the other")
    tb.add_argument("--tables", required=True)
    tb.add_argument("--deal", action="append", required=True)
    tb.add_argument("--referee-total", type=int, default=TABLE_MAX_TOTAL)
    tb.set_defaults(func=tables)
    mg = sub.add_parser("merge", help="join positions made apart, one folder a deal")
    mg.add_argument("--dir", required=True)
    mg.add_argument("parts", nargs="+")
    mg.set_defaults(func=merge)
    r = sub.add_parser("run")
    r.add_argument("--dir", required=True)
    r.add_argument("--tables", required=True)
    r.add_argument("--shard", default="0/1")
    r.add_argument("--deal", default=None, help="only the positions of this deal, written as it was given to make")
    r.add_argument("--name", default=None, help="results-NAME.jsonl; the shard number when not given")
    r.add_argument("--player", choices=("computer", "shipped", "table", "random"), default="computer",
                   help="computer: no endgame table. shipped: its own table, as on the web board. table: the referee's table")
    r.add_argument("--referee-total", type=int, default=TABLE_MAX_TOTAL)
    r.add_argument("--workers", type=int, default=1, help="positions played at a time, against one referee")
    r.add_argument("--reuse-player", action="store_true", help="one engine for all of a worker's positions")
    r.add_argument("--max-ms", type=int, default=1400)
    r.add_argument("--pst", default=DEFAULT_PST,
                   help="the evaluation table the computer plays with: a file, or built-in (the default) for the one "
                        "compiled into the engine. For trying a newly fitted table on the same positions")
    r.add_argument("--limit", type=int, default=0, help="only this many positions of the shard, for a trial")
    r.add_argument("--from-plies", type=int, default=0, help="only positions whose win is at least this many plies away")
    r.add_argument("--search", default="", help="search settings for the computer, such as 'threads=6'")
    r.set_defaults(func=run)
    p = sub.add_parser("report")
    p.add_argument("--dir", required=True)
    p.add_argument("--show", type=int, default=12, help="how many positions that were not won to print")
    p.add_argument("--min-pieces", type=int, default=0, help="the tables of moves count only moves made with this many pieces or more")
    p.add_argument("--failures", default=None, help="also write every position that was not won to this file, one JSON line each")
    p.set_defaults(func=report)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
