"""The computer opponent: the Rust engine, driven over its text protocol.

It plays with the search settings of `weights playing` and the fitted evaluation table compiled into the engine
(`pst built-in`, see docs/evaluation-table.md), which replaced the hand-made weights on 10 Dec 2026, with a fixed number
of positions per move. A clock is kept as a backstop: when the positions would take longer than `max_ms`, the search
stops there and plays the best move it has. That is what keeps every move inside 1.5 seconds. Since the fitted table
made each position cost more, the clock is what ends nearly every move, so the reply to a position depends on how
busy the machine is.

Two things use time that used to be wasted, and both make the reply depend on what the engine did before, so
`keep=False` turns them off where a search has to be a function of its position (docs/thinking-time.md):
  * the engine keeps its table of positions already searched from one move to the next (`weights tt=2`), where it used
    to start every move from an empty one;
  * `ponder(game)` starts a search of the position the opponent is looking at and returns at once. What it works out
    is in that table when the opponent has moved and `choose` is called. It stops after `ponder_ms`, so a board left
    open does not keep a core busy.

Endgame table. Unless a table file is given, a small one (2 pieces a side, about 10 MB, about a second to build) is
built for each new deal in a second engine process while the game goes on, and loaded into the playing engine when it
is ready. It never delays a move: a move asked for before it is ready is searched without it, which only matters for
positions the table could not reach anyway (it covers positions with 2 or fewer pieces a side, and a search from the
start of a game cannot get there in the 12 million positions it is given). Measured gain: docs/table-size-match.md.

Threads. The web computer searches with several (`playing_threads`), which makes it reach deeper in the same time and
means the same position can get a different move on another run. `Computer` itself stays on one unless told, so tests
and measurements repeat. Measured gain: docs/threads.md.
"""
from __future__ import annotations

import os
import tempfile
import threading
import time
from pathlib import Path

from .engine import Game, Move
from .rustengine import RustEngine, RustEngineError, binary_path, parse_move

DEFAULT_POSITIONS = 12_000_000
# The position table makes each position cost more, so for the same thinking time it is given fewer: the equal-time
# match at 12,000,000 positions measured A/B time 1.18 at 9,500,000 and 0.94 at 8,050,000 (docs/search-experiments.md).
TT_SHARE = 8_050_000 / 12_000_000
DEFAULT_MAX_MS = 1400  # under the 1.5 second limit, leaving room for the pipe to the engine and the page
DEFAULT_PONDER_MS = 30_000  # the longest the computer thinks on the opponent's time for one move; 0 is never
DEFAULT_TABLE_K = 3  # pieces a side in the table built for each deal; 0 builds none
DEFAULT_TABLE_MAX_TOTAL = 5  # pieces in all: with k=3 this leaves out the 3v3 slice, which is 82% of the table
# The evaluation: the fitted table compiled into the engine. None plays the hand-made weights, which is what every
# match before 10 Dec 2026 used.
DEFAULT_PST = "built-in"
PLAYING_THREADS = 6  # the count that was tested against one thread (docs/threads.md)


def playing_threads() -> int:
    """Search threads for a game against a person: the tested count, leaving two of the machine's for the browser."""
    return max(1, min(PLAYING_THREADS, (os.cpu_count() or 1) - 2))


def deal_of(game: Game) -> tuple[str, ...]:
    """The five cards of a game, sorted: the same for every position in it."""
    s = game.history()[0][0] if game.log else game.state
    return tuple(sorted([*s.hands[0], *s.hands[1], s.spare]))


def available() -> bool:
    return binary_path() is not None


class Computer:
    def __init__(self, positions: int = DEFAULT_POSITIONS, table: Path | str | None = None, max_ms: int = DEFAULT_MAX_MS,
                 table_k: int = DEFAULT_TABLE_K, table_max_total: int = DEFAULT_TABLE_MAX_TOTAL, tt: bool = True,
                 pst: Path | str | None = DEFAULT_PST, keep: bool = True, ponder_ms: int = DEFAULT_PONDER_MS,
                 search: dict[str, int] | None = None):
        self.positions = positions
        # Search settings to try in place of the engine's own, such as {"qs": 2, "evade": 0}: for matches that
        # compare two of them with everything else as the computer really plays.
        self.search = dict(search or {})
        # Keep the table of positions between moves, and with it allow thinking on the opponent's time.
        self.keep = keep and tt
        self.ponder_ms = ponder_ms if self.keep else 0
        # The fitted evaluation table to play with: a file, "built-in", or None for the hand-made weights.
        self.pst = str(pst) if pst else None
        self.tt = tt  # the search's own table of positions already seen (weights tt=1)
        self.max_ms = max_ms
        self.table = str(table) if table else None  # a file given by the user, for the deal it was built for
        self.table_k = 0 if table else table_k
        # A cap of 2k or more means no cap, so k=2 still builds the whole 2-a-side table.
        self.table_max_total = table_max_total if table_max_total < 2 * table_k else None
        self._dir: tempfile.TemporaryDirectory | None = None
        self._tables: dict[tuple[str, ...], str | None] = {}  # deal -> file when built, None while building or failed
        self._building: dict[tuple[str, ...], threading.Thread] = {}
        self._builders: list[RustEngine] = []  # the engine processes of builds in flight, so close() can end them
        self._closing = False
        self._loaded: tuple[str, ...] | None = None  # the deal whose table the playing engine has loaded
        self._tables_lock = threading.Lock()
        self._engine: RustEngine | None = None
        self._lock = threading.Lock()  # one search at a time on the one engine process
        self.weights_reply = ""

    def describe(self) -> dict:
        """What goes into a saved game, so it is clear later what the opponent was."""
        self.start()
        return {"weights": "playing", "weights_detail": self.weights_reply, "positions_per_move": self.positions,
                "position_table": self.tt, "positions_searched_per_move": self._budget(),
                "position_table_kept": self.keep, "ponder_ms": self.ponder_ms,
                **({"search": self.search} if self.search else {}),
                "evaluation_table": self.pst,
                "max_ms": self.max_ms,
                "table": self.table or self._table_text()}

    def _budget(self) -> int:
        """Positions given to the search: the setting, scaled down when the position table is on so the time is the same."""
        return round(self.positions * TT_SHARE) if self.tt else self.positions

    def _table_text(self) -> str | None:
        if not self.table_k:
            return None
        text = f"built for each deal, {self.table_k} pieces a side"
        return text + (f", at most {self.table_max_total} in all" if self.table_max_total else "")

    def start(self) -> None:
        with self._lock:
            self._start_locked()

    def _start_locked(self) -> None:
        if self._engine is not None:
            if self._engine._proc.poll() is None:
                return
            self._engine.close()  # it died: release its pipes before starting another
            self._engine = None
        self._loaded = None
        e = RustEngine()
        e.use_playing_strength()
        self.weights_reply = e.set_weights(tt=(2 if self.keep else 1) if self.tt else 0, **self.search)
        if self.pst:
            self.weights_reply = e.use_pst(self.pst)
        if self.table:
            e.load_table(self.table)
        self._engine = e

    # ---- the per-deal table ----
    def _build(self, deal: tuple[str, ...]) -> None:
        """Runs in its own thread, with its own engine process, so the playing engine is never kept waiting."""
        path = None
        try:
            with RustEngine() as e:
                with self._tables_lock:
                    if self._closing:
                        return
                    self._builders.append(e)
                e.new_game(deal[:2], deal[2:4], deal[4])  # which cards are whose does not matter, only the five
                # Half the cores: the search for the move being asked for keeps running while this builds.
                e.build_table(self.table_k, threads=max(1, (os.cpu_count() or 2) // 2), max_total=self.table_max_total)
                with self._tables_lock:
                    if self._closing:
                        return
                    if self._dir is None:
                        self._dir = tempfile.TemporaryDirectory(prefix="onitama-tables-")
                    path = str(Path(self._dir.name) / ("-".join(deal) + ".bin"))
                e.save_table(path)
        except (RustEngineError, OSError):
            path = None  # play on without it; one failed build is not retried for this deal
        with self._tables_lock:
            self._tables[deal] = path

    def _use_table_for(self, deal: tuple[str, ...]) -> bool:
        """Load the deal's table into the playing engine if it is ready (and drop another deal's). Start the build if
        this deal has none yet. Returns whether a table is in use for the search that follows."""
        if self.table:
            return True
        if not self.table_k:
            return False
        e = self._engine
        with self._tables_lock:
            if deal not in self._building:
                self._building[deal] = threading.Thread(target=self._build, args=(deal,), daemon=True)
                self._building[deal].start()
            path = self._tables.get(deal)
        if path and self._loaded != deal:
            e.load_table(path)
            self._loaded = deal
        elif not path and self._loaded is not None and self._loaded != deal:
            e.table_off()
            self._loaded = None
        return self._loaded == deal

    def wait_for_table(self, game: Game, timeout: float = 30.0) -> bool:
        """For tests and scripts: wait until the table for this game's deal is built. True if there is one."""
        deal = deal_of(game)
        with self._tables_lock:
            thread = self._building.get(deal)
        if thread is not None:
            thread.join(timeout)
        return bool(self._tables.get(deal))

    def choose(self, game: Game) -> tuple[Move, dict]:
        """The engine's move for the side to move, and what it thought of it."""
        with self._lock:
            for attempt in (1, 2):
                self._start_locked()
                try:
                    e = self._engine
                    with_table = self._use_table_for(deal_of(game))
                    self._set_position(e, game)
                    began = time.perf_counter()
                    r = e.go(self._budget(), max_ms=self.max_ms)
                    took = time.perf_counter() - began
                    info = {"score": r.score, "depth": r.depth, "positions": r.nodes, "verdict": r.verdict,
                            "seconds": round(took, 2), "table": with_table}
                    if r.pondered_nodes:
                        # How far the thinking on the opponent's time had got when this search took over.
                        info.update(pondered_positions=r.pondered_nodes, pondered_depth=r.pondered_depth)
                    return r.move, info
                except RustEngineError:
                    # If the process died, start a fresh one and try once more. A real error repeats and is raised.
                    if attempt == 2 or self._engine._proc.poll() is None:
                        raise

    @staticmethod
    def _set_position(e: RustEngine, game: Game) -> None:
        """The whole game is replayed, so the engine also sees the positions a repetition would count."""
        e.set_position(game.history()[0][0] if game.log else game.state)
        for _, m in game.history():
            e.play(m)

    def ponder(self, game: Game, still_current=None) -> bool:
        """Start thinking about `game`, in which it is the opponent's move, and return at once. True if it started.

        It never waits: if the engine is busy with a search (one whose game was changed under it, say), this move is
        simply not thought ahead. `still_current`, if given, is asked once the engine is free, so a caller whose game
        has moved on in the meantime does not start thinking about a position that is gone."""
        if not self.ponder_ms or game.over:
            return False
        if not self._lock.acquire(blocking=False):
            return False
        try:
            if still_current is not None and not still_current():
                return False
            self._start_locked()
            self._use_table_for(deal_of(game))
            self._set_position(self._engine, game)
            self._engine.ponder(max_ms=self.ponder_ms)
            return True
        except RustEngineError:
            return False  # thinking ahead is an extra: the next `choose` starts a new engine if this one died
        finally:
            self._lock.release()

    def stop_pondering(self) -> None:
        """End thinking on the opponent's time, for a game that is over or abandoned. Never waits for a search."""
        if not self._lock.acquire(blocking=False):
            return
        try:
            if self._engine is not None and self._engine._proc.poll() is None:
                self._engine.ponder_stop()
        except RustEngineError:
            pass
        finally:
            self._lock.release()

    def close(self) -> None:
        with self._lock:
            if self._engine is not None:
                self._engine.close()
                self._engine = None
        # A build still running would go on using half the cores after the game that wanted it is over (a script that
        # plays many games one after another piled them up), so end it now. Its thread then sees the failed pipe.
        with self._tables_lock:
            self._closing = True
            builders, self._builders = self._builders, []
        for builder in builders:
            builder.kill()
        for thread in list(self._building.values()):
            thread.join(30)
        with self._tables_lock:
            if self._dir is not None:
                self._dir.cleanup()
                self._dir = None
            self._tables.clear()
            self._building.clear()
            self._loaded = None
            self._closing = False  # the object can be used again; a later build starts fresh
