"""Look at saved games:  python3 -m onitama games [list]  |  show N [--at MOVE]

N is the number in the list, or the start of a game's id. `--at 12` shows the board after move 12.
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from .record import DEFAULT_DIR, list_games, replay


def _outcome(data: dict) -> str:
    result, human = data.get("result"), data.get("human")
    if result is None:
        return "unfinished"
    if result == "draw":
        return "draw"
    if data["mode"] == "computer":
        return "you won" if result == human else "you lost"
    return f"{result} won"


def _when(data: dict) -> str:
    return datetime.fromisoformat(data["started"]).strftime("%d %b %Y %H:%M IST")


def _find(games, key: str):
    if key.isdigit() and 1 <= int(key) <= len(games):
        return games[int(key) - 1]
    matches = [g for g in games if g[1]["id"].startswith(key)]
    if len(matches) != 1:
        raise SystemExit(f"{key!r} matches {len(matches)} saved games; use a number from the list")
    return matches[0]


def cmd_list(games, args) -> None:
    if not games:
        print(f"No saved games in {args.dir}. Play one with: python3 -m onitama web")
        return
    print(f"{'#':>3}  {'started':<21} {'opponent':<12} {'you':<5} {'moves':>5}  result")
    for n, (_, d) in enumerate(games, 1):
        vs = "computer" if d["mode"] == "computer" else "two-player"
        print(f"{n:>3}  {_when(d):<21} {vs:<12} {d.get('human') or '-':<5} {len(d['moves']):>5}  {_outcome(d)}")


def cmd_show(games, args) -> None:
    path, d = _find(games, args.game)
    deal = d["deal"]
    print(f"{d['id']}   ({path})")
    print(f"started {_when(d)}; {_outcome(d)}")
    print(f"deal: red {', '.join(deal['red'])}; blue {', '.join(deal['blue'])}; spare {deal['spare']}; {deal['first']} moved first")
    if d["mode"] == "computer":
        e = d.get("engine") or {}
        print(f"you played {d['human']}; computer at {e.get('positions_per_move', '?'):,} positions a move"
              + (f", endgame table {e['table']}" if e.get("table") else ""))
    if d.get("notes"):
        print(f"notes: {d['notes']}")
    print()
    for m in d["moves"]:
        who = "computer" if m["by"] == "computer" else ("you" if d["mode"] == "computer" else m["side"])
        extra = ""
        if m.get("engine"):
            e = m["engine"]
            extra = f"   [computer: depth {e['depth']}, {e['seconds']}s" + (f", sees a forced {e['verdict']}" if e["verdict"] != "open" else "") + "]"
        elif d["mode"] == "computer" and m["by"] == "human":
            extra = f"   [you took {m['took']}s]"
        print(f"{m['n']:>3}. {m['side']:<4} {m['move']:<22} {who}{extra}")
    for tb in d["takebacks"]:
        print(f"take-back after move {tb['after_moves']}: {', '.join(tb['undone'])}")
    at = args.at if args.at is not None else len(d["moves"])
    print(f"\nBoard after move {at}:")
    print(replay(d, at).render())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="onitama games", description="List and read saved games.")
    ap.add_argument("--dir", default=str(DEFAULT_DIR), help="where games are saved")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("list")
    s = sub.add_parser("show")
    s.add_argument("game")
    s.add_argument("--at", type=int, help="show the board after this move")
    args = ap.parse_args(argv)
    games = list_games(Path(args.dir))
    {"show": cmd_show}.get(args.cmd, cmd_list)(games, args)
    return 0
