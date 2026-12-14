"""Local web server for the Onitama GUI.

The engine lives here, on the server, and the page only draws what it is sent and
asks for moves. That keeps one copy of the rules. A computer player is just another
source of moves: after the human moves, the page asks for the computer's reply with a
second request, so the human's own move shows at once and the reply follows about a
second later. Every game is saved as it is played (see record.py).

Standard library only. It listens on 127.0.0.1, so nothing outside this machine can
reach it, and it serves a fixed set of files from onitama/web/.
"""
from __future__ import annotations

import argparse
import json
import random
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .cards import COLOR_NAMES
from .computer import DEFAULT_PONDER_MS, DEFAULT_POSITIONS, Computer, available as computer_available, playing_threads
from .engine import SIZE, Game, Move, State, on_board, parse_square, piece_at, square_name, target
from .cli import result_text
from .record import DEFAULT_DIR, Recorder

WEB = Path(__file__).with_name("web")
# Only these are ever served, so a crafted path cannot reach any other file.
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    # the game's own artwork, see onitama/web/img/README.md for where it came from and the rules on sharing it
    "/img/mat.jpg": ("img/mat.jpg", "image/jpeg"),
    "/img/paper.jpg": ("img/paper.jpg", "image/jpeg"),
    "/img/parchment.jpg": ("img/parchment.jpg", "image/jpeg"),
    "/img/card.jpg": ("img/card.jpg", "image/jpeg"),
}
MAX_BODY = 4096


class BadRequest(Exception):
    pass


def _move_text(before: State, move: Move) -> tuple[str, str | None]:
    """A line for the move record, and what it captured if anything."""
    if move.is_pass:
        return f"{move.card}, pass", None
    victim = piece_at(before, move.dst)
    captured = None
    if victim:
        captured = f"{COLOR_NAMES[victim.owner]} {'Master' if victim.master else 'Student'}"
    return f"{move.card} {square_name(move.src)} to {square_name(move.dst)}", captured


def _snapshot(g: Game) -> Game:
    """A copy of the game as it stands, safe to hand to the computer while the real one may change."""
    copy = Game(g._past[0] if g._past else g.state, g.deck, g.repetition_limit)
    for m in g.log:
        copy.play(m)
    return copy


class Session:
    """One game held in memory, with a lock because the server handles requests on threads.

    `mode` is "two-player" (one screen, taking turns) or "computer" (the human plays `human`, the other side is the
    engine). Passing `games_dir` saves every game as it is played; leaving it out saves nothing.
    """

    def __init__(self, seed: int | None = None, game: Game | None = None, *, mode: str = "two-player",
                 human: str = "red", computer: Computer | None = None, games_dir: Path | str | None = None):
        self.lock = threading.Lock()
        self.computer = computer
        self.games_dir = games_dir
        self.version = 0  # bumped by every change, so a reply computed for an older position is thrown away
        self._begin(seed, game, mode, human)
        self._think_ahead()

    def _think_ahead(self) -> None:
        """While the human is choosing a move the computer thinks about the same position, so its reply starts from
        what it worked out. When nobody is waiting on the human (the game is over, or it has no computer) that
        thinking is stopped. Called after every change, without the lock held. It never waits for the engine and
        never fails a request: thinking ahead is an extra."""
        c = self.computer
        if c is None or not hasattr(c, "ponder"):
            return
        with self.lock:
            g = self.game
            playing = self.mode == "computer" and not g.over
            if playing and COLOR_NAMES[g.state.turn] != self.human:
                return  # the computer is about to be asked for its move, and that ends any thinking ahead
            snapshot, version = (_snapshot(g) if playing else None), self.version
        if playing:
            c.ponder(snapshot, still_current=lambda: self.version == version)
        else:
            c.stop_pondering()

    def _begin(self, seed, game, mode, human):
        if mode not in ("two-player", "computer"):
            raise BadRequest("mode is two-player or computer")
        if human not in ("red", "blue", "random"):
            raise BadRequest("you play red, blue or random")
        if mode == "computer" and self.computer is None:
            raise BadRequest("the computer player is not available: build the engine with cargo build --release in rust/")
        self.game = game if game is not None else Game.new(seed=seed)
        self.mode = mode
        self.human = (random.choice(("red", "blue")) if human == "random" else human) if mode == "computer" else None
        self.last_engine: dict | None = None
        self.recorder = Recorder(
            self.games_dir, self.game, mode=mode, human=self.human, seed=seed,
            engine=self.computer.describe() if mode == "computer" else None,
        ) if self.games_dir else None
        self.version += 1

    # ---- actions: each returns the new state for the page ----
    def new(self, seed: int | None = None, mode: str | None = None, human: str | None = None) -> dict:
        with self.lock:
            self._begin(seed, None, mode or self.mode, human or self.human or "red")
            state = self._state()
        self._think_ahead()
        return state

    def move(self, card: object, src: object, dst: object) -> dict:
        with self.lock:
            g = self.game
            if g.over:
                raise BadRequest("the game is over; undo or start a new game")
            if self.mode == "computer" and COLOR_NAMES[g.state.turn] != self.human:
                raise BadRequest("it is the computer's move")
            try:
                move = Move(str(card), None if src is None else parse_square(str(src)),
                            None if dst is None else parse_square(str(dst)))
            except ValueError as e:
                raise BadRequest(str(e)) from None
            if move not in g.legal_moves():
                raise BadRequest(f"illegal move: {move}")
            g.play(move)
            self.version += 1
            if self.recorder:
                self.recorder.move(g, move, "human")
            state = self._state()
        self._think_ahead()
        return state

    def computer_move(self) -> dict:
        """Play the computer's move. Slow (about a second), so the search runs outside the lock."""
        with self.lock:
            g = self.game
            if self.mode != "computer":
                raise BadRequest("this game has no computer player")
            if g.over:
                raise BadRequest("the game is over")
            if COLOR_NAMES[g.state.turn] == self.human:
                raise BadRequest("it is your move")
            snapshot, version = _snapshot(g), self.version
        move, info = self.computer.choose(snapshot)
        with self.lock:
            if self.version != version:
                raise BadRequest("the game changed while the computer was thinking")
            self.game.play(move)
            self.version += 1
            self.last_engine = info
            if self.recorder:
                self.recorder.move(self.game, move, "computer", info)
            state = self._state()
        self._think_ahead()
        return state

    def undo(self) -> dict:
        """Take back your last move. Against the computer that includes its reply, so it is your move again."""
        with self.lock:
            g = self.game
            if self.mode == "computer":
                if not any(COLOR_NAMES[before.turn] == self.human for before, _ in g.history()):
                    raise BadRequest("nothing to undo yet")
            elif not g.log:
                raise BadRequest("nothing to undo yet")
            g.undo()
            count = 1
            if self.mode == "computer" and g.log and COLOR_NAMES[g.state.turn] != self.human:
                g.undo()
                count = 2
            self.version += 1
            self.last_engine = None
            if self.recorder:
                self.recorder.takeback(count)
            state = self._state()
        self._think_ahead()
        return state

    def state(self) -> dict:
        with self.lock:
            return self._state()

    # ---- serialisation ----
    def _state(self) -> dict:
        g = self.game
        s = g.state
        me = s.turn
        legal = g.legal_moves()
        in_play = [*s.hands[0], *s.hands[1], s.spare]

        def sq(x):
            return None if x is None else square_name(x)

        # What each card could reach for the player who would use it: its owner, or the
        # player to move for the spare. Used for hover previews, never to decide a move.
        reach = {}
        for owner, names in ((0, s.hands[0]), (1, s.hands[1]), (me, {s.spare})):
            mine = {p.square for p in s.pieces if p.owner == owner}
            for name in names:
                reach[name] = [
                    {"src": square_name(p.square), "dst": square_name(d)}
                    for p in sorted((p for p in s.pieces if p.owner == owner), key=lambda p: p.square)
                    for off in g.deck[name].moves
                    if on_board(d := target(owner, p.square, off)) and d not in mine
                ]

        history = []
        for n, (before, move) in enumerate(g.history(), start=1):
            text, captured = _move_text(before, move)
            history.append({"n": n, "side": COLOR_NAMES[before.turn], "text": text, "captured": captured,
                            "src": sq(move.src), "dst": sq(move.dst)})

        return {
            "turn": COLOR_NAMES[me],
            "over": g.over,
            "result": g.result,
            "resultText": result_text(g) if g.over else None,
            "pieces": [{"owner": COLOR_NAMES[p.owner], "master": p.master, "sq": square_name(p.square)}
                       for p in sorted(s.pieces, key=lambda p: (p.owner, p.square))],
            "hands": {"red": sorted(s.hands[0]), "blue": sorted(s.hands[1])},
            "spare": s.spare,
            "legal": [{"card": m.card, "src": sq(m.src), "dst": sq(m.dst),
                       "capture": bool(m.dst and piece_at(s, m.dst))} for m in legal],
            "mustPass": bool(legal) and legal[0].is_pass,
            "reach": reach,
            "history": history,
            "last": ({"src": sq(g.log[-1].src), "dst": sq(g.log[-1].dst)} if g.log else None),
            "repeats": g.seen[s],
            "repeatLimit": g.repetition_limit,
            "cards": {n: {"moves": [list(m) for m in g.deck[n].moves],
                          "stamp": COLOR_NAMES[g.deck[n].stamp], "tint": g.deck[n].tint} for n in in_play},
            "firstMover": COLOR_NAMES[g._past[0].turn if g._past else s.turn],
            "mode": self.mode,
            "human": self.human,
            "engineAvailable": self.computer is not None,
            "engineToMove": self.mode == "computer" and not g.over and COLOR_NAMES[s.turn] != self.human,
            "engineDepth": self.last_engine["depth"] if self.last_engine else None,
            "recordFile": (f"games/{self.recorder.path.name}" if self.recorder and self.recorder.path else None),
            "spareAtStart": (g._past[0].spare if g._past else s.spare),
            "size": SIZE,
        }


def make_handler(session: Session):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Onitama"

        def log_message(self, fmt, *args):  # keep the terminal quiet
            pass

        def _send(self, status: int, body: bytes, ctype: str):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload: dict):
            self._send(status, json.dumps(payload).encode(), "application/json")

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/api/state":
                return self._json(200, session.state())
            if path in STATIC:
                name, ctype = STATIC[path]
                # The artwork is not part of the public copy, so a listed image may well be absent.
                if (WEB / name).is_file():
                    return self._send(200, (WEB / name).read_bytes(), ctype)
            self._json(404, {"error": "not found"})

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY:
                    return self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "request too large"})
                raw = self.rfile.read(length) if length else b"{}"
                try:
                    body = json.loads(raw or b"{}")
                except ValueError:
                    raise BadRequest("the request body is not valid JSON") from None
                if not isinstance(body, dict):
                    raise BadRequest("the request body must be a JSON object")
                if path == "/api/move":
                    return self._json(200, session.move(body.get("card"), body.get("src"), body.get("dst")))
                if path == "/api/computer":
                    return self._json(200, session.computer_move())
                if path == "/api/undo":
                    return self._json(200, session.undo())
                if path == "/api/new":
                    seed = body.get("seed")
                    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
                        raise BadRequest("seed must be a whole number")
                    mode, human = body.get("mode"), body.get("human")
                    for value, name in ((mode, "mode"), (human, "human")):
                        if value is not None and not isinstance(value, str):
                            raise BadRequest(f"{name} must be text")
                    return self._json(200, session.new(seed, mode, human))
                self._json(404, {"error": "not found"})
            except BadRequest as e:
                self._json(400, {"error": str(e)})

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8765, seed: int | None = None, *, mode: str = "two-player",
          human: str = "red", positions: int = DEFAULT_POSITIONS, table: str | None = None,
          games_dir: Path | str | None = None, ponder_ms: int = DEFAULT_PONDER_MS,
          threads: int | None = None) -> ThreadingHTTPServer:
    search = {"threads": playing_threads() if threads is None else threads}
    computer = Computer(positions, table, ponder_ms=ponder_ms, search=search) if computer_available() else None
    server = ThreadingHTTPServer((host, port), make_handler(Session(
        seed, mode=mode if computer or mode == "two-player" else "two-player", human=human, computer=computer,
        games_dir=games_dir,
    )))
    server.daemon_threads = True
    server.computer = computer
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="onitama web", description="Play Onitama in a browser, against the computer or a friend.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--seed", type=int, help="deal the first game with this seed")
    parser.add_argument("--two-player", action="store_true", help="start in two-player mode instead of against the computer")
    parser.add_argument("--human", choices=["red", "blue", "random"], default="red", help="the colour you play against the computer")
    parser.add_argument("--positions", type=int, default=DEFAULT_POSITIONS,
                        help=f"positions the computer looks at per move (default {DEFAULT_POSITIONS:,}, about 1.3 seconds)")
    parser.add_argument("--table", help="an endgame table file made by rust/target/release/build_table, for the deal it was built for")
    parser.add_argument("--ponder-seconds", type=float, default=DEFAULT_PONDER_MS / 1000,
                        help="the longest the computer thinks on your time for one move, which keeps its search threads busy "
                             f"(default {DEFAULT_PONDER_MS // 1000}; 0 turns it off)")
    parser.add_argument("--threads", type=int, choices=range(1, 65), metavar="N",
                        help=f"threads the computer searches with (default {playing_threads()} on this machine)")
    parser.add_argument("--games", default=str(DEFAULT_DIR), help="where games are saved (default: games/ in the project)")
    parser.add_argument("--no-record", action="store_true", help="do not save games")
    args = parser.parse_args(argv)
    try:
        server = serve(port=args.port, seed=args.seed, mode="two-player" if args.two_player else "computer",
                       human=args.human, positions=args.positions, table=args.table,
                       ponder_ms=round(args.ponder_seconds * 1000), threads=args.threads,
                       games_dir=None if args.no_record else args.games)
    except OSError as e:
        print(f"Could not start on port {args.port}: {e.strerror}. Try --port with another number.")
        return 1
    if server.computer is None:
        print("The computer player is not built, so this is two-player only. To build it: cd rust && cargo build --release")
    print(f"Onitama is running at http://127.0.0.1:{args.port}/  (Ctrl-C to stop)")
    print("Saving games to " + ("nowhere (--no-record)" if args.no_record else args.games))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
        if server.computer is not None:
            server.computer.close()
    return 0
