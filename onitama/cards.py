"""The 16 base-game move cards, loaded from cards.json.

Kept separate from the engine so tests can build tiny synthetic decks
(for example a card with no usable move) without touching the real data.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

RED, BLUE = 0, 1
COLOR_NAMES = ("red", "blue")

DEFAULT_PATH = Path(__file__).with_name("cards.json")


@dataclass(frozen=True)
class Card:
    name: str
    # (forward, right) offsets from the player's own point of view.
    moves: tuple[tuple[int, int], ...]
    # Colour of the stamp in the card's corner. When the card is the spare at
    # setup, the player with this colour moves first.
    stamp: int
    # Colour of the name bar and move squares on the printed card. Drawing only, not a rule.
    tint: str = "green"


def load_deck(path: Path | str | None = None) -> dict[str, Card]:
    """Read the deck and check it is the shape the rules need."""
    data = json.loads(Path(path or DEFAULT_PATH).read_text(encoding="utf8"))
    deck: dict[str, Card] = {}
    for raw in data["cards"]:
        name = raw["name"]
        if name in deck:
            raise ValueError(f"duplicate card {name!r}")
        if raw["stamp"] not in COLOR_NAMES:
            raise ValueError(f"{name}: stamp must be red or blue, got {raw['stamp']!r}")
        moves = tuple((int(f), int(r)) for f, r in raw["moves"])
        if not moves or (0, 0) in moves:
            raise ValueError(f"{name}: a card needs at least one move and none may be (0, 0)")
        tint = raw.get("tint", "green")
        if tint not in ("red", "blue", "green"):
            raise ValueError(f"{name}: tint must be red, blue or green, got {tint!r}")
        deck[name] = Card(name, moves, COLOR_NAMES.index(raw["stamp"]), tint)
    return deck
