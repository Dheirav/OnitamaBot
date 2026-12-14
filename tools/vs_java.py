"""The computer opponent against a different engine: Maximilian Bennedich's Java Onitama engine.

Every earlier result compared versions of our own engine with each other. This plays ours, exactly as the web board
runs it (`onitama.computer.Computer`), against his search through tools/java/Bridge.java, with our Python rules engine
as the referee. That also makes it a rules check: his engine has its own move generator, so a move of his that our
referee calls illegal is a disagreement about the rules, and it is recorded.

Setup, so the two sides get the same chance:
  * the same wall clock per move for both (default 1400 ms, the web computer's own limit);
  * each opening is played twice with the colours swapped. An opening is a random deal (our shuffle of the 16 cards) and
    a few random plies, so games do not all start the same way;
  * one Computer per opening, so its endgame table is built for that deal, as in a real game.

Rules, where the two engines differ: the referee is ours. A game is a draw by our threefold repetition rule, and also
at 198 plies, which is his engine's own cap (it has no repetition rule), so no game can run forever.

    python3 tools/vs_java.py run --dir docs/vs-java-run1 --openings 100 --shard 0/3
    python3 tools/vs_java.py report --dir docs/vs-java-run1

The Java classes are compiled once from a clone of his repository, see --classes and tools/java/Bridge.java.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from onitama.cards import BLUE, COLOR_NAMES, RED  # noqa: E402
from onitama.computer import DEFAULT_MAX_MS, DEFAULT_POSITIONS, DEFAULT_TABLE_K, Computer  # noqa: E402
from onitama.engine import Game, Move, parse_square, square_name  # noqa: E402
from onitama.rustengine import RustEngine  # noqa: E402

PLY_CAP = 198  # his engine's own limit for a game


class JavaEngine:
    def __init__(self, classes: str):
        self.proc = subprocess.Popen(
            ["java", "-XX:+UseSerialGC", "-Xmx768m", "-cp", classes, "Bridge"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        # JIT warm-up, so the first real move is not slower than the rest.
        start = "bbBbb" + "." * 15 + "rrRrr"
        self.ask(2000, 0, start, ["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")

    def ask(self, ms: int, player: int, board: str, red: list[str], blue: list[str], spare: str,
            depth: int | None = None) -> str:
        tail = "" if depth is None else f" {depth}"
        self.proc.stdin.write(f"go {ms} {player} {board} {red[0]} {red[1]} {blue[0]} {blue[1]} {spare}{tail}\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("the Java engine stopped")
        return line.strip()

    def close(self) -> None:
        try:
            self.proc.stdin.write("quit\n")
            self.proc.stdin.flush()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def board_text(game: Game) -> str:
    """His board string: rank 5 first, a to e within a rank, r/b students and R/B masters."""
    by_square = {p.square: p for p in game.state.pieces}
    out = []
    for y in range(4, -1, -1):
        for x in range(5):
            p = by_square.get((x, y))
            if p is None:
                out.append(".")
            else:
                c = "b" if p.owner == BLUE else "r"
                out.append(c.upper() if p.master else c)
    return "".join(out)


class FixedDepth:
    """Our engine searching to a fixed depth with no clock and no endgame table, for the equal-depth comparison.
    It has the two methods of `Computer` that the game loop uses."""

    def __init__(self, depth: int, weights: str, pst: str | None = None):
        self.depth = depth
        self.engine = RustEngine()
        self.engine.call("weights default")
        self.engine.call("weights " + weights)
        if pst:
            self.engine.use_pst(pst)

    def choose(self, game: Game) -> tuple[Move, dict]:
        e = self.engine
        first = game.history()[0][0] if game.log else game.state
        e.set_position(first)
        for _, m in game.history():
            e.play(m)
        began = time.perf_counter()
        r = e.go(4_000_000_000, max_depth=self.depth)
        return r.move, {"score": r.score, "depth": r.depth, "positions": r.nodes, "verdict": r.verdict,
                        "seconds": round(time.perf_counter() - began, 2)}

    def close(self) -> None:
        self.engine.close()


class FixedNodes:
    """Our engine searching a fixed number of positions a move, with no clock and no endgame table, so a match is the
    same on any machine. With `weights` holding tt=2 the table of positions is kept from move to move, and with
    `ponder_nodes` the engine also thinks that many positions about the position the opponent gets, before the opponent
    moves, as it would on the opponent's time. One of these is made for each opening, so nothing carries over between
    games of different deals."""

    def __init__(self, nodes: int, weights: str, pst: str | None = None, ponder_nodes: int = 0):
        self.nodes, self.ponder_nodes = nodes, ponder_nodes
        self.engine = RustEngine()
        self.engine.call("weights default")
        self.engine.call("weights " + weights)
        if pst:
            self.engine.use_pst(pst)

    def choose(self, game: Game) -> tuple[Move, dict]:
        e = self.engine
        first = game.history()[0][0] if game.log else game.state
        e.set_position(first)
        for _, m in game.history():
            e.play(m)
        began = time.perf_counter()
        r = e.go(self.nodes)
        info = {"score": r.score, "depth": r.depth, "positions": r.nodes, "verdict": r.verdict}
        if self.ponder_nodes and e.play(r.move) == "none":
            e.ponder(self.ponder_nodes)
            info["pondered_positions"], info["pondered_depth"] = e.ponder_wait()
        info["seconds"] = round(time.perf_counter() - began, 2)
        return r.move, info

    def close(self) -> None:
        self.engine.close()


def java_move(java: JavaEngine, game: Game, ms: int, depth: int | None = None) -> tuple[Move, dict]:
    s = game.state
    began = time.perf_counter()
    reply = java.ask(ms, s.turn, board_text(game), sorted(s.hands[RED]), sorted(s.hands[BLUE]), s.spare, depth)
    took = time.perf_counter() - began
    p = reply.split()
    if p[0] != "move":
        raise ValueError(f"no move from the Java engine: {reply!r}")
    move = Move(p[1], parse_square(p[2]), parse_square(p[3]))
    return move, {"score": int(p[4]), "depth": int(p[5]), "nodes": int(p[6]), "seconds": round(took, 2)}


def opening(seed: int, plies: int) -> Game | None:
    """A random deal and a few random plies. None if the opening already ended the game (it is skipped)."""
    game = Game.new(seed=seed)
    rng = random.Random(seed ^ 0x5EED)
    for _ in range(plies):
        moves = game.legal_moves()
        if not moves:
            return None
        game.play(rng.choice(moves))
        if game.over:
            return None
    return game


def play_game(seed: int, plies: int, computer_color: int, computer, java: JavaEngine, ms: int,
              java_depth: int | None = None) -> dict:
    game = opening(seed, plies)
    if game is None:
        return {"opening": seed, "skipped": True}
    start_plies = game.plies
    moves: list[dict] = []
    error = None
    while not game.over and game.plies < PLY_CAP:
        legal = game.legal_moves()
        if not legal:
            error = "no legal moves and no pass"
            break
        mover = game.state.turn
        who = "computer" if mover == computer_color else "java"
        if len(legal) == 1 and legal[0].is_pass:
            move, info = legal[0], {}
        elif who == "computer":
            move, info = computer.choose(game)
            info = {k: info[k] for k in ("score", "depth", "positions", "verdict", "seconds", "table",
                                         "pondered_positions", "pondered_depth") if k in info}
        else:
            move, info = java_move(java, game, ms, java_depth)
        if move not in legal:
            error = f"{who} played a move our referee calls illegal: {move}"
            moves.append({"by": who, "move": str(move), "illegal": True, **info})
            break
        moves.append({"by": who, "move": str(move), **info})
        game.play(move)
    if error:
        end, winner = "error", None
    elif game.winner is not None:
        end, winner = "capture or arch", COLOR_NAMES[game.winner]
    elif game.draw:
        end, winner = "repetition", None
    else:
        end, winner = "ply cap", None
    result = "draw" if winner is None else ("computer" if winner == COLOR_NAMES[computer_color] else "java")
    return {"opening": seed, "computer": COLOR_NAMES[computer_color], "result": result, "end": end, "error": error,
            "plies": game.plies, "opening_plies": start_plies, "moves": moves}


def run(args) -> None:
    out = Path(args.dir)
    out.mkdir(parents=True, exist_ok=True)
    i, n = (int(x) for x in args.shard.split("/"))
    path = out / f"games-{i}.jsonl"
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf8").splitlines():
            g = json.loads(line)
            done.add((g["opening"], g.get("computer")))
    seeds = [args.seed + k for k in range(args.openings)][i::n]
    if not args.classes or not (Path(args.classes) / "Bridge.class").exists():
        raise SystemExit(f"no Bridge.class in --classes {args.classes!r}: compile the Java engine first (docs/SITUATION.md)")
    java = JavaEngine(args.classes)
    began = time.time()
    finished = 0
    try:
        for seed in seeds:
            if opening(seed, args.opening_plies) is None:
                with path.open("a", encoding="utf8") as f:
                    f.write(json.dumps({"opening": seed, "skipped": True}) + "\n")
                continue
            pst = None if args.pst == "off" else args.pst
            if args.nodes:
                if not args.depth:
                    raise SystemExit("--nodes needs --depth for the Java engine: nothing in that mode is timed")
                computer = FixedNodes(args.nodes, args.weights, pst, args.ponder_nodes)
            elif args.depth:
                computer = FixedDepth(args.our_depth or args.depth, args.weights, pst)
            else:
                search = dict((k, int(v)) for k, v in (kv.split("=") for kv in args.search.split()))
                computer = Computer(positions=args.positions, max_ms=args.max_ms, tt=not args.no_tt,
                                    table_k=0 if args.no_table else DEFAULT_TABLE_K, pst=pst, keep=not args.no_keep,
                                    search=search)
            try:
                for color in (RED, BLUE):
                    if (seed, COLOR_NAMES[color]) in done:
                        continue
                    g = play_game(seed, args.opening_plies, color, computer, java,
                                  600_000 if args.depth else args.ms, args.depth or None)
                    with path.open("a", encoding="utf8") as f:
                        f.write(json.dumps(g) + "\n")
                    finished += 1
            finally:
                computer.close()
            per = (time.time() - began) / max(1, finished)
            print(f"opening {seed} [{finished}/{len(seeds) * 2}, {per:.0f}s per game]", flush=True)
    finally:
        java.close()
    print(f"finished {finished} games", flush=True)


def report(args) -> None:
    games = []
    for p in sorted(Path(args.dir).glob("games-*.jsonl")):
        for line in p.read_text(encoding="utf8").splitlines():
            g = json.loads(line)
            if not g.get("skipped"):
                games.append(g)
    if not games:
        print("no games yet")
        return
    tally = {"computer": 0, "java": 0, "draw": 0}
    for g in games:
        tally[g["result"]] += 1
    n = len(games)
    score = (tally["computer"] + tally["draw"] / 2) / n
    decisive = tally["computer"] + tally["java"]
    # Chance of a split at least this lopsided, in either direction, if each decisive game were a coin flip.
    more = max(tally["computer"], tally["java"])
    p = min(1.0, 2 * sum(math.comb(decisive, k) for k in range(more, decisive + 1)) / 2 ** decisive) if decisive else 1.0
    print(f"{n} games: computer {tally['computer']} wins, {tally['java']} losses, {tally['draw']} draws"
          f" = {100 * score:.1f}%  (chance of a split this lopsided if equal, two-sided, draws left out: {p:.2g})")
    for color in ("red", "blue"):
        sub = [g for g in games if g["computer"] == color]
        t = {k: sum(g["result"] == k for g in sub) for k in tally}
        print(f"  computer as {color}: {t['computer']} wins, {t['java']} losses, {t['draw']} draws ({len(sub)} games)")
    ends = {}
    for g in games:
        ends[g["end"]] = ends.get(g["end"], 0) + 1
    print("  how the games ended:", ", ".join(f"{k} {v}" for k, v in sorted(ends.items())))
    errors = [g for g in games if g["end"] == "error"]
    print(f"  rule disagreements or errors: {len(errors)}")
    for g in errors[:5]:
        print(f"    opening {g['opening']} ({g['computer']}): {g['error']}")
    print(f"  plies per game: mean {sum(g['plies'] for g in games) / n:.1f}")
    for who in ("computer", "java"):
        secs = [m["seconds"] for g in games for m in g["moves"] if m["by"] == who and "seconds" in m]
        deps = [m["depth"] for g in games for m in g["moves"] if m["by"] == who and "depth" in m]
        if secs:
            print(f"  {who}: mean {sum(secs) / len(secs):.2f}s per move (longest {max(secs):.2f}s), "
                  f"mean depth {sum(deps) / len(deps):.1f}")
    pairs: dict[int, dict] = {}
    for g in games:
        pairs.setdefault(g["opening"], {})[g["computer"]] = g["result"]
    both = [v for v in pairs.values() if len(v) == 2]
    if both:
        flip = sum(1 for v in both if v["red"] == "computer" and v["blue"] == "computer")
        lost = sum(1 for v in both if v["red"] == "java" and v["blue"] == "java")
        print(f"  openings played both ways: {len(both)}; computer won both {flip}, lost both {lost}, "
              f"split or drawn {len(both) - flip - lost}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--dir", required=True)
    r.add_argument("--openings", type=int, default=100)
    r.add_argument("--shard", default="0/1", help="i/n: this process plays every n-th opening, starting at i")
    r.add_argument("--seed", type=int, default=770000)
    r.add_argument("--opening-plies", type=int, default=4, help="random plies after the deal, so games differ")
    r.add_argument("--ms", type=int, default=DEFAULT_MAX_MS, help="wall clock per move for the Java engine")
    r.add_argument("--max-ms", type=int, default=DEFAULT_MAX_MS, help="clock backstop for the computer")
    r.add_argument("--positions", type=int, default=DEFAULT_POSITIONS, help="the computer's position setting")
    r.add_argument("--no-tt", action="store_true", help="the computer without the position table")
    r.add_argument("--no-table", action="store_true", help="the computer without the endgame table")
    r.add_argument("--depth", type=int, default=0,
                   help="equal-depth mode: both engines search to this nominal depth, no clock, no endgame table")
    r.add_argument("--our-depth", type=int, default=0, help="with --depth: a different depth for our engine")
    r.add_argument("--nodes", type=int, default=0,
                   help="with --depth: our engine searches this many positions a move instead of to that depth, and the "
                        "Java engine still searches to --depth. For comparing settings of ours that change how deep it "
                        "gets for the same work (tt=2 in --weights keeps the table of positions between moves)")
    r.add_argument("--ponder-nodes", type=int, default=0,
                   help="with --nodes and tt=2: positions our engine thinks ahead after each of its moves")
    r.add_argument("--search", default="",
                   help='timed mode: search settings in place of the engine\'s own, such as "qs=2 evade=0"')
    r.add_argument("--no-keep", action="store_true",
                   help="timed mode: a new table of positions for every move, as every match before 11 Dec 2026 had")
    r.add_argument("--weights", default="race=6 atk_master=40 mobility=3 escapes=10 qs=2 tt=1",
                   help="with --depth: our engine's weights and search settings. The default is what the computer played "
                        "until 11 Dec 2026 and is left alone so that the run scripts under docs/ still play the same "
                        "games. What it plays now is qs=9 evade=2 in place of qs=2 (docs/capture-search.md)")
    r.add_argument("--pst", default="off",
                   help="a fitted evaluation table for our engine: a file, or built-in for the one the web computer "
                        "plays with. The default, off, is the hand-made weights, which every baseline used")
    r.add_argument("--classes", default=os.environ.get("ONITAMA_JAVA_CLASSES"),
                   help="where his compiled classes and Bridge.class are (or set ONITAMA_JAVA_CLASSES). They live in a "
                        "scratch folder, which goes with the session, so there is no default: docs/SITUATION.md says "
                        "how to compile them again")
    rp = sub.add_parser("report")
    rp.add_argument("--dir", required=True)
    a = ap.parse_args()
    run(a) if a.cmd == "run" else report(a)


if __name__ == "__main__":
    main()
