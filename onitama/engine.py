"""Onitama rules engine.

Rules come from the official Arcane Wonders rulebook, see RULES.md for the
sources and for the choices that are ours and not the rulebook's (the
threefold repetition draw and how a "position" is defined for it).

Coordinates are (x, y) with x = 0..4 from file a to e and y = 0..4 from rank 1
to 5. Red starts on y = 0 and moves toward +y, blue starts on y = 4 and moves
toward -y.
"""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, replace

from .cards import BLUE, COLOR_NAMES, RED, Card, load_deck

SIZE = 5
# The Temple Arch each player starts on and the other player must reach.
ARCH = {RED: (2, 0), BLUE: (2, 4)}
# Which way each player calls "forward" on the y axis.
FORWARD = {RED: 1, BLUE: -1}

Square = tuple[int, int]


@dataclass(frozen=True)
class Piece:
    owner: int
    master: bool
    x: int
    y: int

    @property
    def square(self) -> Square:
        return (self.x, self.y)


@dataclass(frozen=True)
class Move:
    card: str
    src: Square | None
    dst: Square | None

    @property
    def is_pass(self) -> bool:
        return self.src is None

    def __str__(self) -> str:
        if self.is_pass:
            return f"{self.card} pass"
        return f"{self.card} {square_name(self.src)}-{square_name(self.dst)}"


@dataclass(frozen=True)
class State:
    """Everything that decides what can happen next.

    Both hands and the spare card are public (the rulebook has every card
    face up), so nothing here is hidden from either player. The state is
    hashable on purpose: the repetition rule counts how often it recurs.
    """

    pieces: frozenset[Piece]
    hands: tuple[frozenset[str], frozenset[str]]
    spare: str
    turn: int


def square_name(sq: Square) -> str:
    return "abcde"[sq[0]] + str(sq[1] + 1)


def parse_square(text: str) -> Square:
    text = text.strip().lower()
    if len(text) != 2 or text[0] not in "abcde" or text[1] not in "12345":
        raise ValueError(f"not a square: {text!r}")
    return ("abcde".index(text[0]), int(text[1]) - 1)


def on_board(sq: Square) -> bool:
    return 0 <= sq[0] < SIZE and 0 <= sq[1] < SIZE


def piece_at(state: State, square: Square) -> Piece | None:
    return next((p for p in state.pieces if p.square == square), None)


def initial_pieces() -> frozenset[Piece]:
    pieces = set()
    for owner, y in ((RED, 0), (BLUE, SIZE - 1)):
        for x in range(SIZE):
            # The Master sits on the Temple Arch, the four Students beside it.
            pieces.add(Piece(owner, master=(x == 2), x=x, y=y))
    return frozenset(pieces)


def initial_state(red_hand, blue_hand, spare: str, first: int) -> State:
    names = [*red_hand, *blue_hand, spare]
    if len(red_hand) != 2 or len(blue_hand) != 2 or len(set(names)) != 5:
        raise ValueError("setup needs two cards each plus one different spare card")
    return State(initial_pieces(), (frozenset(red_hand), frozenset(blue_hand)), spare, first)


def target(piece_owner: int, piece: Square, offset: tuple[int, int]) -> Square:
    """Where a card offset lands for the player who owns the pawn.

    The card is read from the owner's own seat, so for blue both axes flip.
    """
    forward, right = offset
    s = FORWARD[piece_owner]
    return (piece[0] + right * s, piece[1] + forward * s)


def legal_moves(state: State, deck: dict[str, Card]) -> list[Move]:
    me = state.turn
    mine = sorted((p for p in state.pieces if p.owner == me), key=lambda p: p.square)
    occupied = {p.square for p in mine}
    moves = []
    for card in sorted(state.hands[me]):
        for piece in mine:
            for offset in deck[card].moves:
                dst = target(me, piece.square, offset)
                # Off the board and onto your own pawn are the only illegal
                # landings. Jumping over anything is allowed, and so is
                # landing on a Temple Arch or on an enemy (that captures).
                if on_board(dst) and dst not in occupied:
                    moves.append(Move(card, piece.square, dst))
    if not moves:
        # No legal move: you must pass, but you still swap one of your cards.
        moves = [Move(card, None, None) for card in sorted(state.hands[me])]
    return moves


def apply_move(state: State, move: Move) -> tuple[State, int | None]:
    """Play a move that has already been checked. Returns the new state and the winner, if any."""
    me, opp = state.turn, 1 - state.turn
    if move.card not in state.hands[me]:
        raise ValueError(f"{move.card} is not in the hand of {COLOR_NAMES[me]}")
    pieces = set(state.pieces)
    winner = None
    if not move.is_pass:
        by_square = {p.square: p for p in pieces}
        mover = by_square.get(move.src)
        if mover is None or mover.owner != me:
            raise ValueError(f"{COLOR_NAMES[me]} has no pawn on {square_name(move.src)}")
        victim = by_square.get(move.dst)
        if victim is not None and victim.owner == me:
            raise ValueError("cannot land on your own pawn")
        pieces.discard(mover)
        if victim is not None:
            pieces.discard(victim)
            if victim.master:
                winner = me  # Way of the Stone, by any pawn
        pieces.add(replace(mover, x=move.dst[0], y=move.dst[1]))
        if mover.master and move.dst == ARCH[opp]:
            winner = me  # Way of the Stream, only the Master counts
    hands = list(state.hands)
    # The used card goes to the opponent's side and becomes the next spare,
    # while the mover takes the old spare into hand for next turn.
    hands[me] = (hands[me] - {move.card}) | {state.spare}
    return State(frozenset(pieces), (hands[0], hands[1]), move.card, opp), winner


class Game:
    """One game: the current state plus the result and the repetition count."""

    def __init__(self, state: State, deck: dict[str, Card] | None = None, repetition_limit: int = 3):
        self.deck = deck if deck is not None else load_deck()
        self.state = state
        self.repetition_limit = repetition_limit
        self.winner: int | None = None
        self.draw = False
        self.plies = 0
        self.log: list[Move] = []
        self._past: list[State] = []  # the state before each logged move, for undo
        # How many times each full position has occurred, the start included.
        self.seen: Counter[State] = Counter({state: 1})

    @classmethod
    def from_cards(cls, red_hand, blue_hand, spare: str, first: int | None = None,
                   deck: dict[str, Card] | None = None, **kw) -> "Game":
        deck = deck if deck is not None else load_deck()
        if first is None:
            first = deck[spare].stamp  # the spare card's stamp colour moves first
        return cls(initial_state(red_hand, blue_hand, spare, first), deck, **kw)

    @classmethod
    def new(cls, seed: int | None = None, deck: dict[str, Card] | None = None, **kw) -> "Game":
        deck = deck if deck is not None else load_deck()
        names = sorted(deck)
        random.Random(seed).shuffle(names)
        # Two cards each and a fifth turned over. The other cards are not used.
        return cls.from_cards(names[0:2], names[2:4], names[4], deck=deck, **kw)

    @property
    def over(self) -> bool:
        return self.winner is not None or self.draw

    @property
    def result(self) -> str | None:
        if self.winner is not None:
            return COLOR_NAMES[self.winner]
        return "draw" if self.draw else None

    def legal_moves(self) -> list[Move]:
        return [] if self.over else legal_moves(self.state, self.deck)

    def play(self, move: Move) -> None:
        if self.over:
            raise ValueError("the game is over")
        if move not in legal_moves(self.state, self.deck):
            raise ValueError(f"illegal move: {move}")
        before = self.state
        self.state, winner = apply_move(before, move)
        self._past.append(before)
        self.plies += 1
        self.log.append(move)
        if winner is not None:
            self.winner = winner
            return
        self.seen[self.state] += 1
        # House rule, not in the rulebook. A pass counts as a move here.
        if self.seen[self.state] >= self.repetition_limit:
            self.draw = True

    def history(self) -> list[tuple[State, Move]]:
        """Every move played so far with the state it was played from, oldest first."""
        return list(zip(self._past, self.log))

    def undo(self) -> Move:
        """Take back the last move, including one that ended the game. Returns the move."""
        if not self.log:
            raise ValueError("nothing to undo")
        if self.winner is None:
            # A winning position is never counted, every other one is, a drawn one included.
            self.seen[self.state] -= 1
        self.state = self._past.pop()
        self.winner = None
        self.draw = False
        self.plies -= 1
        return self.log.pop()

    def render(self) -> str:
        s = self.state
        by_square = {p.square: p for p in s.pieces}
        lines = [f"blue: {' '.join(sorted(s.hands[BLUE]))}", "    a b c d e"]
        for y in range(SIZE - 1, -1, -1):
            row = []
            for x in range(SIZE):
                p = by_square.get((x, y))
                if p is None:
                    row.append("+" if (x, y) in ARCH.values() else ".")
                else:
                    ch = "b" if p.owner == BLUE else "r"
                    row.append(ch.upper() if p.master else ch)
            lines.append(f"  {y + 1} " + " ".join(row))
        lines.append(f"red:  {' '.join(sorted(s.hands[RED]))}")
        lines.append(f"spare: {s.spare}    to move: {COLOR_NAMES[s.turn]}")
        if self.over:
            lines.append(f"result: {self.result}")
        return "\n".join(lines)
