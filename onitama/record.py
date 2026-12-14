"""Saved games.

Every game played in the web page is written to a JSON file under `games/`, after every move, so a game that is
abandoned half way is still there. The file holds enough to replay it exactly (the deal, the first mover and each
move in order) and enough to learn from it later (who played each move, how long it took, what the computer thought
of its own move, the take-backs, and the result).

Times are in IST because that is where the games are played. The file is rewritten whole each time through a
temporary file, so a crash cannot leave half a game.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .cards import COLOR_NAMES
from .engine import Game, Move

try:
    from zoneinfo import ZoneInfo

    IST = ZoneInfo("Asia/Kolkata")
except Exception:  # a machine without the time zone database still gets the right offset
    IST = timezone(timedelta(hours=5, minutes=30), "IST")

FORMAT = 1
DEFAULT_DIR = Path(__file__).resolve().parent.parent / "games"


def now() -> datetime:
    return datetime.now(IST)


class Recorder:
    """The record of one game. Create one per game and call `move`, `takeback` and `save` as it goes."""

    def __init__(self, directory: Path | str | None, game: Game, *, mode: str, human: str | None,
                 engine: dict | None = None, seed: int | None = None):
        self.directory = Path(directory) if directory else None
        started = now()
        first = game.state
        self.data = {
            "format": FORMAT,
            "id": f"{started:%Y%m%d-%H%M%S}-{'vs-computer' if mode == 'computer' else 'two-player'}",
            "started": started.isoformat(timespec="seconds"),
            "mode": mode,
            "human": human,
            "seed": seed,
            "deal": {
                "red": sorted(first.hands[0]), "blue": sorted(first.hands[1]), "spare": first.spare,
                "first": COLOR_NAMES[first.turn],
            },
            "engine": engine,
            "moves": [],
            "takebacks": [],
            "result": None,
            "finished": None,
            "notes": "",
        }
        self._clock = time.monotonic()
        self._last = self._clock
        self.save()

    @property
    def path(self) -> Path | None:
        return self.directory / f"{self.data['id']}.json" if self.directory else None

    def move(self, game: Game, move: Move, by: str, engine_info: dict | None = None) -> None:
        """Record `move`, which has just been played on `game`. `by` is "human" or "computer"."""
        t = time.monotonic()
        entry = {
            "n": len(self.data["moves"]) + 1,
            "side": COLOR_NAMES[game.history()[-1][0].turn],
            "by": by,
            "move": str(move),
            "at": round(t - self._clock, 1),
            "took": round(t - self._last, 1),
        }
        if engine_info:
            entry["engine"] = engine_info
        self._last = t
        self.data["moves"].append(entry)
        if game.over:
            self.data["result"] = game.result
            self.data["finished"] = now().isoformat(timespec="seconds")
        self.save()

    def takeback(self, count: int) -> None:
        """The last `count` moves were taken back. They stay in the file, under `takebacks`."""
        if count <= 0:
            return
        undone = self.data["moves"][-count:]
        del self.data["moves"][-count:]
        self.data["takebacks"].append({
            "after_moves": len(self.data["moves"]),
            "at": round(time.monotonic() - self._clock, 1),
            "undone": [m["move"] for m in undone],
        })
        self.data["result"] = None
        self.data["finished"] = None
        self._last = time.monotonic()
        self.save()

    def save(self) -> None:
        if not self.directory:
            return
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.path
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
        os.replace(tmp, path)


def load(path: Path | str) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf8"))
    if data.get("format") != FORMAT:
        raise ValueError(f"{path}: not a saved game this version understands (format {data.get('format')!r})")
    return data


def replay(data: dict, upto: int | None = None) -> Game:
    """Rebuild the game from a saved file, up to and including move number `upto` (all of them by default)."""
    from .rustengine import parse_move  # the one place that reads "Tiger c1-c3" back into a move

    deal = data["deal"]
    game = Game.from_cards(deal["red"], deal["blue"], deal["spare"], COLOR_NAMES.index(deal["first"]))
    for entry in data["moves"][:upto]:
        game.play(parse_move(entry["move"]))
    return game


def list_games(directory: Path | str | None = None) -> list[tuple[Path, dict]]:
    """Saved games, oldest first. Files that are not saved games are skipped."""
    folder = Path(directory) if directory else DEFAULT_DIR
    out = []
    for path in sorted(folder.glob("*.json")):
        try:
            out.append((path, load(path)))
        except (ValueError, OSError, json.JSONDecodeError):
            continue
    return out
