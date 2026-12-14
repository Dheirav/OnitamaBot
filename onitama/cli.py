"""Play Onitama in a terminal, two people at one keyboard.

Design notes, so the choices can be argued with:
- Everything is public in this game, so the screen shows all five cards as small
  grids (recognition over recall) and the only thing the player has to decide each
  turn is a card, then a pawn, then a square.
- Card grids are drawn in board orientation for the seat that reads them. Blue
  moves down the screen, so blue's cards are turned upside down, exactly as on a
  real table. An "x" on a card is then the very square the pawn lands on, with no
  mental flipping for either player.
- Input is liberal: card by number, name or the first letters, squares in any case,
  and the whole move in one line ("dragon c1 a3", or just "c1 a3" when only one card
  can make it). Every error says what was wrong and what to type instead.
- Mistakes are undoable (`undo`, `back`), and quitting a game in progress asks first.
- Colour is only ever a second signal. Pieces are also told apart by letter, so the
  screen works with NO_COLOR, in a pipe and for colour-blind players.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from typing import Callable

from .cards import BLUE, COLOR_NAMES, RED, Card
from .engine import ARCH, FORWARD, SIZE, Game, Move, parse_square, piece_at, square_name

SQUARE = re.compile(r"^[a-e][1-5]$")
TOKEN = re.compile(r"[a-e][1-5]|[a-z]+|[0-9]+")
BOARD_W = 15  # rank label plus five cells, padded
CARD_W = 11   # a 9 wide card grid plus a gap, wide enough for "1 Elephant"

COMMANDS = {"?": "help", "h": "help", "help": "help", "u": "undo", "undo": "undo",
            "q": "quit", "quit": "quit", "exit": "quit", "b": "back", "back": "back"}

HELP = """\
How to play
  Each turn: pick one of your two cards and move one pawn to a square it shows
  (o is the pawn, x are the squares it can reach). The card then goes to the
  other side and you take the spare. Each card is drawn from its owner's seat.
  Win by capturing the other Master, or by walking your Master onto the other
  Temple Arch (+). Pawns jump over anything, but never land on a friend.
Typing
  card: 1, 2 or its name        square: c1
  whole move at once: "dragon c1 a3", or just "c1 a3"
  back   undo a choice inside a move      undo   take back the last move
  help   show this text                   quit   leave the game"""


class Command(Exception):
    """Raised from inside a move prompt when the player types undo or quit."""

    def __init__(self, name: str):
        self.name = name


class Style:
    """ANSI colour when asked for, plain text otherwise. Never the only signal."""

    def __init__(self, color: bool):
        self.color = color

    def _wrap(self, text: str, code: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.color and text.strip() else text

    def owner(self, text: str, who: int) -> str:
        return self._wrap(text, "1;91" if who == RED else "1;94")

    def strong(self, text: str) -> str:
        return self._wrap(text, "1")

    def dim(self, text: str) -> str:
        return self._wrap(text, "2")

    def mark(self, text: str) -> str:
        return self._wrap(text, "1;7")


def card_grid(card: Card, seat: int) -> list[str]:
    """The card as five 9 character rows, in board orientation for the seat that reads it."""
    s = FORWARD[seat]
    rows = []
    for i in range(5):
        cells = []
        for j in range(5):
            offset = ((2 - i) * s, (j - 2) * s)  # (forward, right) for that seat
            cells.append("o" if (i, j) == (2, 2) else "x" if offset in card.moves else ".")
        rows.append(" ".join(cells))
    return rows


def _pad(visible: str, painted: str, width: int) -> str:
    return painted + " " * max(0, width - len(visible))


def screen(game: Game, style: Style, highlight: dict | None = None) -> str:
    """Seven lines: owners, card names and board files, then five rows of board beside card grids."""
    state, deck = game.state, game.deck
    mover = state.turn
    live = not game.over
    highlight = highlight or {}

    # Left to right: blue's two cards, the spare, red's two cards. The spare is drawn from the
    # seat of the player to move, because that player takes it after moving.
    columns = []
    for seat, names in ((BLUE, sorted(state.hands[BLUE])), (None, [state.spare]), (RED, sorted(state.hands[RED]))):
        for name in names:
            columns.append((mover if seat is None else seat, name))
    mover_hand = sorted(state.hands[mover])

    def owner_label(who: int) -> str:
        text = COLOR_NAMES[who].upper() + (" to move" if live and who == mover else "")
        return _pad(text, style.owner(text, who), 2 * CARD_W)

    header = " " * BOARD_W + owner_label(BLUE) + _pad("SPARE", style.dim("SPARE"), CARD_W) + owner_label(RED)

    names = "    a b c d e".ljust(BOARD_W)
    for seat, name in columns:
        if live and seat == mover and name in mover_hand and name != state.spare:
            label = f"{mover_hand.index(name) + 1} {name}"
            names += _pad(label, style.owner(label, seat), CARD_W)
        else:
            names += _pad(name, name, CARD_W)

    grids = [card_grid(deck[name], seat) for seat, name in columns]
    pieces = {p.square: p for p in state.pieces}
    lines = [header, names]
    for row, y in enumerate(range(SIZE - 1, -1, -1)):
        cells = []
        for x in range(SIZE):
            mark = highlight.get((x, y))
            piece = pieces.get((x, y))
            if mark:
                cells.append(style.mark(mark))
            elif piece:
                letter = ("B" if piece.master else "b") if piece.owner == BLUE else ("R" if piece.master else "r")
                cells.append(style.owner(letter, piece.owner))
            else:
                cells.append(style.dim("+" if (x, y) in ARCH.values() else "."))
        line = f"  {y + 1} " + " ".join(cells)
        line += " " * (BOARD_W - (4 + 2 * SIZE - 1))
        for (seat, _), grid in zip(columns, grids):
            painted = " ".join(
                style.owner(c, seat) if c == "x" else style.dim(c) if c == "." else style.strong(c)
                for c in grid[row].split(" ")
            )
            line += _pad(grid[row], painted, CARD_W)
        lines.append(line.rstrip())
    return "\n".join(l.rstrip() for l in lines)


def describe(game: Game, move: Move) -> str:
    who = COLOR_NAMES[game.state.turn]
    if move.is_pass:
        return f"{who} passes and swaps {move.card}."
    text = f"{who} plays {move.card} {square_name(move.src)} to {square_name(move.dst)}"
    victim = piece_at(game.state, move.dst)
    if victim:
        text += f", capturing the {COLOR_NAMES[victim.owner]} {'Master' if victim.master else 'Student'}"
    return text + "."


def result_text(game: Game) -> str:
    if game.draw:
        return f"Draw: the same position has now occurred {game.repetition_limit} times."
    winner = game.winner
    loser = 1 - winner
    if not any(p.master and p.owner == loser for p in game.state.pieces):
        how = f"the {COLOR_NAMES[loser]} Master was captured"
    else:
        how = f"the {COLOR_NAMES[winner]} Master reached the Temple Arch"
    return f"{COLOR_NAMES[winner].capitalize()} wins: {how}."


def _resolve_card(token: str, hand: list[str], game: Game) -> tuple[str | None, str | None]:
    options = ", ".join(f"{i + 1} {c}" for i, c in enumerate(hand))
    if token.isdigit():
        i = int(token)
        if 1 <= i <= len(hand):
            return hand[i - 1], None
        return None, f"There is no card {token}. Choose {options}."
    matches = [c for c in hand if c.lower().startswith(token)]
    if len(matches) == 1:
        return matches[0], None
    if len(matches) > 1:
        return None, f'"{token}" could be {" or ".join(matches)}. Type more of the name, or use its number.'
    if any(c.lower().startswith(token) for c in game.deck):
        return None, f"{token.capitalize()} is not in your hand. Your cards: {options}."
    return None, f'"{token}" is not a card or a square. Try {options}, a square like c1, or ? for help.'


def choose_move(game: Game, read: Callable[[str], str], write: Callable[[str], None], style: Style) -> Move:
    """Ask for a card, a pawn and a destination, in any order the player likes, and return a legal move."""
    state = game.state
    me = state.turn
    who = COLOR_NAMES[me]
    legal = game.legal_moves()
    forced_pass = legal[0].is_pass
    hand = sorted(state.hands[me])
    options = ", ".join(f"{i + 1} {c}" for i, c in enumerate(hand))
    card = src = dst = None
    shown = None
    if forced_pass:
        write(f"{who.capitalize()} has no legal move and must pass, but still swaps a card.")

    def movers(c):
        return sorted({m.src for m in legal if m.card == c and not m.is_pass})

    def targets(c, s):
        return sorted({m.dst for m in legal if m.card == c and m.src == s})

    def names(squares):
        return " ".join(square_name(q) for q in squares)

    while True:
        if card and forced_pass:
            return Move(card, None, None)
        if card and src and dst:
            return Move(card, src, dst)
        if card is None:
            held = f" for {square_name(src)}" + (f"-{square_name(dst)}" if dst else "") if src else ""
            prompt = f"{who}> card{' to swap' if forced_pass else held} [{options}]: "
        elif src is None:
            prompt = f"{who}> {card}: which pawn? [{names(movers(card))}]: "
        else:
            if shown != (card, src):
                marks = {q: "!" if piece_at(state, q) else "*" for q in targets(card, src)}
                write(screen(game, style, marks))
                write("  * can move here    ! can capture here")
                shown = (card, src)
            prompt = f"{who}> {card} from {square_name(src)} to? [{names(targets(card, src))}]: "

        line = read(prompt).strip().lower()
        if not line:
            write("  Type a card (1 or 2), a square like c1, or ? for help.")
            continue
        if line in COMMANDS:
            command = COMMANDS[line]
            if command == "help":
                write(HELP)
            elif command == "back":
                if dst is not None:
                    dst = None
                elif src is not None:
                    src = None
                elif card is not None:
                    card = None
                else:
                    write("  Nothing to go back to.")
            else:
                raise Command(command)
            continue

        error = None
        for word in line.split():
            if re.fullmatch(r"[a-z]\d+", word) and not SQUARE.match(word):
                error = f'"{word}" is not a square. Squares run from a1 to e5.'
        for token in [] if error else TOKEN.findall(line):
            if SQUARE.match(token):
                if forced_pass:
                    error = "You have no pawn move this turn. Choose a card to swap."
                    break
                square = parse_square(token)
                own = piece_at(state, square)
                picks_a_pawn = own is not None and own.owner == me and any(
                    m.src == square and (card is None or m.card == card) for m in legal)
                if src is not None and dst is None and picks_a_pawn:
                    src = square  # a friend is never a legal landing, so this can only mean "pick this pawn instead"
                elif src is None:
                    src = square
                elif dst is None:
                    dst = square
                else:
                    error = "A move is one card, one pawn and one square. Type back to change one."
                    break
            else:
                chosen, error = _resolve_card(token, hand, game)
                if error:
                    break
                card = chosen

        if error is None and src is not None:
            sq = square_name(src)
            own = piece_at(state, src)
            if own is None:
                error = f"{sq} is empty. Pick one of your pawns."
            elif own.owner != me:
                error = f"{sq} holds a {COLOR_NAMES[own.owner]} pawn, not yours."
            elif card and src not in movers(card):
                error = f"The pawn on {sq} cannot move with {card}. {card} can move: {names(movers(card))}."
            elif not any(m.src == src for m in legal):
                error = f"The pawn on {sq} has no move with either card."
            if error:
                src = dst = None
        if error is None and src is not None and dst is not None:
            if card:
                if Move(card, src, dst) not in legal:
                    error = (f"{card} cannot take the pawn on {square_name(src)} to {square_name(dst)}. "
                             f"It can reach: {names(targets(card, src))}.")
                    dst = None
            else:
                candidates = [c for c in hand if Move(c, src, dst) in legal]
                if len(candidates) == 1:
                    card = candidates[0]
                elif not candidates:
                    error = f"No card of yours takes the pawn on {square_name(src)} to {square_name(dst)}."
                    dst = None
                else:
                    error = f"{' and '.join(candidates)} can both do that. Choose the card."
        if error:
            write(f"  {error}")


def banner(game: Game) -> str:
    state = game.state
    first = COLOR_NAMES[state.turn]
    lines = ["Onitama: capture the other Master, or walk yours onto the other Temple Arch (+)."]
    if game.plies == 0 and game.deck[state.spare].stamp == state.turn:
        lines.append(f"The spare card, {state.spare}, has a {first} stamp, so {first} moves first.")
    else:
        lines.append(f"{first.capitalize()} moves first.")
    lines.append("Type ? for help.")
    return "\n".join(lines)


def play(game: Game, read: Callable[[str], str], write: Callable[[str], None], style: Style) -> str | None:
    """Run a game to its end or until someone quits. Returns the result, or None if it was abandoned."""
    write(banner(game))
    write("")
    write(screen(game, style))
    while True:
        try:
            if game.over:
                command = COMMANDS.get(read("Type undo to take back the last move, or quit: ").strip().lower())
                if command == "undo":
                    _undo(game, write, style)
                elif command == "quit":
                    return game.result
                elif command == "help":
                    write(HELP)
                continue
            write("")
            move = choose_move(game, read, write, style)
        except Command as c:
            if c.name == "undo":
                _undo(game, write, style)
                continue
            if game.plies == 0 or read("Quit and abandon this game? [y/N] ").strip().lower() in ("y", "yes"):
                return None
            continue
        except EOFError:
            write("")
            return game.result
        note = describe(game, move)
        game.play(move)
        write(note)
        write(screen(game, style))
        if game.over:
            write("")
            write(result_text(game))


def _undo(game: Game, write, style: Style) -> None:
    if not game.log:
        write("  Nothing to undo yet.")
        return
    undone = game.undo()
    who = COLOR_NAMES[game.state.turn]
    write(f"Took back {who}'s move ({undone}). {who.capitalize()} to move again.")
    write(screen(game, style))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="onitama", description="Play Onitama at one keyboard.")
    parser.add_argument("--seed", type=int, help="deal the same cards every time")
    parser.add_argument("--no-color", action="store_true", help="plain text (also set by NO_COLOR)")
    args = parser.parse_args(argv)
    color = (not args.no_color and sys.stdout.isatty()
             and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb")
    try:
        play(Game.new(seed=args.seed), input, print, Style(color))
    except KeyboardInterrupt:
        print()
    return 0
