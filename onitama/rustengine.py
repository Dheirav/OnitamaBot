"""Python side of the Rust core: start it, talk to it, and play it against the Python engine.

The Rust engine is a separate program that reads one command per line and
answers one line, so there is no extension module and nothing to pip install.
Build it once with `cargo build --release` inside `rust/`.

The Python engine stays the referee in this project. `tests/test_rust_oracle.py`
replays games through both and compares every move list and every position.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .cards import BLUE, RED, COLOR_NAMES
from .engine import Game, Move, State, parse_square, square_name

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BINARY = ROOT / "rust" / "target" / "release" / "onitama-engine"


class RustEngineError(RuntimeError):
    """The engine answered `err ...` or stopped answering."""


def binary_path(path: Path | str | None = None) -> Path | None:
    # ONITAMA_ENGINE lets a long match keep using a copy of the engine while the source is rebuilt.
    p = Path(path) if path else Path(os.environ.get("ONITAMA_ENGINE") or DEFAULT_BINARY)
    return p if p.exists() else None


def state_text(state: State) -> str:
    """The engine's text form of a position: `board25 red,hand blue,hand spare turn`."""
    board = ["."] * 25
    for p in state.pieces:
        ch = "r" if p.owner == RED else "b"
        board[p.y * 5 + p.x] = ch.upper() if p.master else ch
    red = ",".join(sorted(state.hands[RED]))
    blue = ",".join(sorted(state.hands[BLUE]))
    return f"{''.join(board)} {red} {blue} {state.spare} {COLOR_NAMES[state.turn]}"


def move_text(move: Move) -> str:
    """How the engine spells a move in `play` and in `moves`: `Tiger a1-a3` or `Tiger pass`."""
    return str(move)


def parse_move(text: str) -> Move:
    card, rest = text.split(" ", 1)
    if rest == "pass":
        return Move(card, None, None)
    src, dst = rest.split("-")
    return Move(card, parse_square(src), parse_square(dst))


@dataclass(frozen=True)
class SearchReply:
    move: Move
    score: int
    depth: int
    nodes: int
    verdict: str  # "win" and "loss" are forced results, "open" is only an estimate
    # What a search on the opponent's time (`ponder`) had done when this search ended it: 0 if there was none.
    pondered_nodes: int = 0
    pondered_depth: int = 0


class RustEngine:
    def __init__(self, path: Path | str | None = None):
        exe = binary_path(path)
        if exe is None:
            raise RustEngineError("the Rust engine is not built: run `cargo build --release` in rust/")
        self._proc = subprocess.Popen(
            [str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
        )

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def kill(self) -> None:
        """End the process now. A busy engine (a table build) does not read `quit` until it is done, so close() would wait."""
        if self._proc.poll() is None:
            self._proc.kill()
            self._proc.wait(timeout=5)
        for pipe in (self._proc.stdin, self._proc.stdout):
            if pipe and not pipe.closed:
                try:
                    pipe.close()
                except OSError:
                    pass

    def close(self) -> None:
        if self._proc.poll() is None:
            try:
                self._proc.stdin.write("quit\n")
                self._proc.stdin.flush()
            except OSError:
                pass
            self._proc.wait(timeout=5)
        for pipe in (self._proc.stdin, self._proc.stdout):
            if pipe and not pipe.closed:
                pipe.close()
        for pipe in (self._proc.stdin, self._proc.stdout):
            if pipe and not pipe.closed:
                pipe.close()

    def call(self, line: str) -> str:
        """Send one command and return the text after `ok`. Raises on `err`."""
        if self._proc.poll() is not None:
            raise RustEngineError("the Rust engine has stopped")
        self._proc.stdin.write(line + "\n")
        self._proc.stdin.flush()
        reply = self._proc.stdout.readline().rstrip("\n")
        if reply.startswith("ok"):
            return reply[2:].strip()
        raise RustEngineError(f"{line!r}: {reply or 'no reply'}")

    # Commands, one method each.

    def set_position(self, state: State) -> None:
        self.call("setpos " + state_text(state))

    def new_game(self, red_hand, blue_hand, spare: str, first: int | None = None) -> None:
        tail = "" if first is None else " " + COLOR_NAMES[first]
        self.call(f"new {' '.join(red_hand)} {' '.join(blue_hand)} {spare}{tail}")

    def play(self, move: Move) -> str:
        """Play a move; returns the result so far: red, blue, draw or none."""
        return self.call("play " + move_text(move)).removeprefix("result ").strip()

    def undo(self) -> None:
        self.call("undo")

    def moves(self) -> list[str]:
        reply = self.call("moves")
        return reply.split(";") if reply else []

    def state(self) -> tuple[str, str]:
        """The position text and the result."""
        text = self.call("state")
        pos, result = text.rsplit(" ", 1)
        return pos, result

    def perft(self, depth: int) -> int:
        return int(self.call(f"perft {depth}"))

    def go(self, nodes: int, max_depth: int = 64, max_ms: int | None = None) -> SearchReply:
        """Search. `max_ms` also stops the search after that many milliseconds, as a backstop for a slow machine."""
        w = self.call(f"go {nodes} {max_depth}" + (f" {max_ms}" if max_ms is not None else "")).split()
        # bestmove <card> <from-to|pass> score S depth D nodes N verdict
        i = w.index("score")
        pondered = (int(w[i + 8]), int(w[i + 9])) if w[i + 7:i + 8] == ["pondered"] else (0, 0)
        return SearchReply(parse_move(" ".join(w[1:i])), int(w[i + 1]), int(w[i + 3]), int(w[i + 5]), w[i + 6], *pondered)

    def ponder(self, nodes: int = 4_000_000_000, max_ms: int | None = None) -> None:
        """Think about the current position in the background, for at most `nodes` positions or `max_ms`, and return
        at once. What it works out stays in the engine's table of positions for the next `go`, so it needs
        `set_weights(tt=2)`. Any later command ends it before that command is answered."""
        self.call(f"ponder {nodes}" + (f" {max_ms}" if max_ms is not None else ""))

    def ponder_stop(self) -> tuple[int, int] | None:
        """End the background search now. Returns (positions, depth) it reached, or None if none was running."""
        return self._pondered(self.call("ponder stop"))

    def ponder_wait(self) -> tuple[int, int] | None:
        """Wait until the background search has used its positions or its time. Returns as `ponder_stop`."""
        return self._pondered(self.call("ponder wait"))

    @staticmethod
    def _pondered(reply: str) -> tuple[int, int] | None:
        w = reply.split()
        return (int(w[1]), int(w[2])) if w[0] == "pondered" else None

    def load_table(self, path: Path | str) -> str:
        """Make `go` use an endgame table. Takes a few seconds for a 1 GB file."""
        return self.call(f"table load {path}")

    def build_table(self, k: int = 2, threads: int | None = None, max_total: int | None = None) -> str:
        """Build the endgame table for the current game's five cards (k pieces a side, at most max_total in all) and
        use it. k=2 takes about a second and 10 MB; k=3 takes minutes and 1.2 GB; k=3 with max_total=5 leaves out the
        3v3 slice."""
        cmd = f"table build {k}"
        if max_total is not None:
            cmd += f" {threads or 0} {max_total}"
        elif threads:
            cmd += f" {threads}"
        return self.call(cmd)

    def save_table(self, path: Path | str) -> None:
        self.call(f"table save {path}")

    def table_off(self) -> None:
        self.call("table off")

    def probe(self) -> str:
        """The loaded table's value for the current position: "win 5", "loss 4", "draw" or "none"."""
        return self.call("probe")

    def use_playing_strength(self) -> str:
        """The strongest evaluation and search settings found so far. A new engine starts on the original evaluation."""
        return self.call("weights playing")

    def set_weights(self, **weights: int) -> str:
        """Set evaluation weights used by `go`, for example `set_weights(atk_master=40)`. No arguments resets them."""
        if not weights:
            return self.call("weights default")
        return self.call("weights " + " ".join(f"{k}={v}" for k, v in weights.items()))

    def use_pst(self, path: Path | str | None) -> str:
        """Make `go` use a fitted evaluation table (rust/src/pst.rs) in place of the weights: a file, the string
        "built-in" for the one compiled into the engine, or None for no table. `use_playing_strength` and
        `set_weights()` with no arguments turn it off again, so call this after them."""
        if path is None:
            return self.call("pst off")
        if any(c.isspace() for c in str(path)):
            raise RustEngineError(f"the engine's commands are split on spaces, so a table's path cannot hold one: {path!r}")
        return self.call(f"pst {path}")

    def bench(self, nodes: int) -> str:
        return self.call(f"bench {nodes}")


class RustPlayer:
    """Chooses moves for one side of a Python `Game`, with a node budget per move."""

    def __init__(self, engine: RustEngine, nodes: int = 200_000):
        self.engine = engine
        self.nodes = nodes

    def choose(self, game: Game) -> Move:
        # Replay the whole game so the engine also sees the repetition history.
        first = game.history()[0][0] if game.log else game.state
        self.engine.set_position(first)
        for _, m in game.history():
            self.engine.play(m)
        return self.engine.go(self.nodes).move
