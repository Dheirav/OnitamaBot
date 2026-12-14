"""Two checks of the search with several threads (14 Dec 2026).

`same`: with one thread the engine must search exactly as the build before the change did.
`depth`: how deep a move gets in the 1.4 s clock with 1 to 8 threads, on an idle machine.
"""
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from onitama.engine import Game  # noqa: E402
from onitama.rustengine import RustEngine  # noqa: E402

OLD = ROOT / "docs/threads-run1/bin/onitama-engine-before"
NEW = ROOT / "rust/target/release/onitama-engine"


def positions(n, seed, low, high):
    rng = random.Random(seed)
    out, g = [], 0
    while len(out) < n:
        game = Game.new(seed=seed * 1000 + g)
        g += 1
        for _ in range(rng.randrange(low, high)):
            if game.over:
                break
            game.play(rng.choice(game.legal_moves()))
        if not game.over:
            out.append(game)
    return out


def setup(e, game):
    e.set_position(game.history()[0][0] if game.log else game.state)
    for _, m in game.history():
        e.play(m)


def run(binary, games, budget, ms=None, **settings):
    out, secs, nodes, depth = [], 0.0, 0, []
    with RustEngine(binary) as e:
        e.use_playing_strength()
        e.set_weights(**settings)
        e.use_pst("built-in")
        for game in games:
            setup(e, game)
            t = time.perf_counter()
            r = e.go(budget, max_ms=ms)
            secs += time.perf_counter() - t
            nodes += r.nodes
            out.append((str(r.move), r.score, r.depth, r.nodes))
            if r.verdict == "open":
                depth.append(r.depth)
    return out, nodes, secs, depth


if sys.argv[1] == "same":
    games = positions(60, 2, 2, 30)
    for tt in (1, 2):
        a, an, asec, _ = run(OLD, games, 300_000, tt=tt)
        b, bn, bsec, _ = run(NEW, games, 300_000, tt=tt, threads=1)
        print(f"tt={tt}: identical (move, score, depth, positions) {sum(x == y for x, y in zip(a, b))} of {len(a)}; "
              f"million positions a second {an / asec / 1e6:.2f} before, {bn / bsec / 1e6:.2f} now")
else:
    games = positions(150, 11, 0, 12)
    base = None
    for threads in (1, 2, 3, 4, 6, 8):
        # 8,050,000 positions is what the web computer gives the main thread.
        _, nodes, secs, depth = run(NEW, games, 8_050_000, ms=1400, tt=2, threads=threads)
        d = sum(depth) / len(depth)
        base = base or d
        print(f"threads {threads}: mean depth {d:.2f} ({d - base:+.2f}) on {len(depth)} open positions, "
              f"{nodes / secs / 1e6:5.1f} million positions a second, mean {secs / len(games):.2f} s a move", flush=True)
