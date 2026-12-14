"""Game for game: did table B do better than table A against the same opponent on the same openings?

    python3 tools/pair_matches.py A_DIR B_DIR [A_DIR2 B_DIR2 ...]

Each DIR is a match folder of tools/vs_java.py. A game is named by its opening and by the colour the computer had,
so the two folders of a pair hold the same games played by two versions of the computer. For every game both
played, B's result is better, worse or the same as A's (a win is better than a draw, a draw better than a loss).
The sign test asks how likely a split of better against worse at least this lopsided is if the two versions were
equal. With more than one pair of folders the last block adds them up, for a rule that asks for a test over
several sets of openings together.

A match score has the noise of every game in it. This comparison only has the noise of the games that came out
differently, which is why it can see a difference that two scores side by side cannot.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

WORTH = {"computer": 2, "draw": 1, "java": 0}


def games(folder: str) -> dict[tuple[int, str], dict]:
    out = {}
    for p in sorted(Path(folder).glob("games-*.jsonl")):
        for line in p.read_text(encoding="utf8").splitlines():
            g = json.loads(line)
            if not g.get("skipped"):
                out[(g["opening"], g["computer"])] = g
    return out


def score(gs) -> str:
    gs = list(gs)
    w, d, l = (sum(g["result"] == k for g in gs) for k in ("computer", "draw", "java"))
    return f"{100 * (w + d / 2) / len(gs):.1f}% ({w} wins, {l} losses, {d} draws)" if gs else "no games"


def sign_test(better: int, worse: int) -> float:
    n, more = better + worse, max(better, worse)
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(more, n + 1)) / 2 ** n) if n else 1.0


def compare(a_dir: str, b_dir: str) -> tuple[int, int, int]:
    a, b = games(a_dir), games(b_dir)
    both = sorted(set(a) & set(b))
    better = sum(WORTH[b[k]["result"]] > WORTH[a[k]["result"]] for k in both)
    worse = sum(WORTH[b[k]["result"]] < WORTH[a[k]["result"]] for k in both)
    errors = sum(g["end"] == "error" for g in list(a.values()) + list(b.values()))
    print(f"A {a_dir}: {len(a)} games, {score(a.values())}")
    print(f"B {b_dir}: {len(b)} games, {score(b.values())}")
    print(f"  games both played: {len(both)} (only in A {len(set(a) - set(b))}, only in B {len(set(b) - set(a))}), "
          f"errors or rule disagreements: {errors}")
    print(f"  on those games: A {score(a[k] for k in both)}, B {score(b[k] for k in both)}")
    print(f"  B better {better}, worse {worse}, the same {len(both) - better - worse}"
          f"   (chance of a split this lopsided if equal: {sign_test(better, worse):.3g})")
    return better, worse, len(both)


def main() -> None:
    dirs = sys.argv[1:]
    if not dirs or len(dirs) % 2:
        raise SystemExit(__doc__)
    total = [0, 0, 0]
    for i in range(0, len(dirs), 2):
        for j, v in enumerate(compare(dirs[i], dirs[i + 1])):
            total[j] += v
        print()
    if len(dirs) > 2:
        better, worse, n = total
        print(f"all {len(dirs) // 2} sets together: {n} games, B better {better}, worse {worse}"
              f"   (chance of a split this lopsided if equal: {sign_test(better, worse):.3g})")


if __name__ == "__main__":
    main()
