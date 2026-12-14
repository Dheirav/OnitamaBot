"""Time that used to be wasted: the table of positions kept from one move to the next, and thinking on the opponent's time.

Both make a search depend on the searches before it, so what is tested here is that the old work is really reused,
that it is thrown away when it has stopped being true, that a search in the background never holds a command up, and
that the web session starts and stops that thinking at the right moments.
"""
import tempfile
import time
import unittest
from pathlib import Path

from onitama.cards import COLOR_NAMES
from onitama.computer import Computer, available
from onitama.engine import Game
from onitama.rustengine import RustEngine, RustEngineError
from onitama.server import Session

FOREVER = 4_000_000_000  # positions: a search given this many only ends when it is stopped


def put(e: RustEngine, game: Game) -> None:
    e.set_position(game.history()[0][0] if game.log else game.state)
    for _, m in game.history():
        e.play(m)


def kept_engine(*more: str) -> RustEngine:
    e = RustEngine()
    e.call("weights playing")
    e.call("weights tt=2")
    for line in more:
        e.call(line)
    return e


def middle_game(seed: int = 5, plies: int = 4) -> Game:
    """A quiet position: a search 9 deep stays open and looks at about 300,000 positions (seed 5)."""
    g = Game.new(seed=seed)
    for _ in range(plies):
        g.play(g.legal_moves()[len(g.legal_moves()) // 2])
    assert not g.over
    return g


@unittest.skipUnless(available(), "the Rust engine is not built")
class TheKeptTable(unittest.TestCase):
    def test_the_next_move_of_the_game_starts_from_what_the_last_search_worked_out(self):
        game = middle_game()
        with kept_engine() as e, kept_engine() as fresh:
            put(e, game)
            mine = e.go(FOREVER, 9)
            game.play(mine.move)
            put(fresh, game)
            reply = fresh.go(FOREVER, 6).move  # any sensible reply for the other side
            game.play(reply)
            put(e, game)
            put(fresh, game)
            after, cold = e.go(FOREVER, 7), fresh.go(FOREVER, 7)
            # The first search saw this position two plies down and searched it 7 deep there.
            self.assertLess(after.nodes * 5, cold.nodes, f"kept {after.nodes}, from nothing {cold.nodes}")
            self.assertIn(after.move, game.legal_moves())

    def test_a_table_made_for_each_search_gives_the_same_answer_every_time(self):
        game = middle_game()
        with RustEngine() as e:
            e.call("weights playing")  # tt=1
            put(e, game)
            self.assertEqual(e.go(200_000), e.go(200_000))

    def test_anything_that_changes_what_a_position_is_worth_empties_it(self):
        game = middle_game()
        changes = {
            "weights": ["weights atk_master=0"],
            "evaluation table": ["pst built-in"],
            "endgame table": ["table build 1"],
            "endgame table off": ["table build 1", "table off"],
        }
        for name, lines in changes.items():
            with self.subTest(name), kept_engine() as e, kept_engine() as fresh:
                put(e, game)
                put(fresh, game)
                first = e.go(FOREVER, 7)
                for line in lines[:-1]:
                    e.call(line)
                    fresh.call(line)
                if len(lines) > 1:
                    first = e.go(FOREVER, 7)  # fill the table again, so only the last change is what empties it
                e.call(lines[-1])
                fresh.call(lines[-1])
                # Had the old results been kept, this search would find them and look at next to nothing.
                self.assertEqual(e.go(FOREVER, 7), fresh.go(FOREVER, 7))
                self.assertGreater(first.nodes, 1000)

    def test_a_new_game_does_not_need_an_empty_table(self):
        # The table is keyed by the whole position, cards included, so another game's entries are simply not found.
        with kept_engine() as e, kept_engine() as fresh:
            put(e, middle_game(seed=5))
            e.go(FOREVER, 7)
            other = middle_game(seed=6)
            put(e, other)
            put(fresh, other)
            a, b = e.go(FOREVER, 7), fresh.go(FOREVER, 7)
            self.assertEqual((a.move, a.score, a.depth), (b.move, b.score, b.depth))


@unittest.skipUnless(available(), "the Rust engine is not built")
class ThinkingOnTheOpponentsTime(unittest.TestCase):
    def test_what_it_works_out_is_there_for_the_reply(self):
        game = middle_game()
        with kept_engine() as e, kept_engine() as fresh, kept_engine() as same:
            put(e, game)
            e.ponder(600_000)
            nodes, depth = e.ponder_wait()
            self.assertGreaterEqual(nodes, 600_000)
            self.assertGreaterEqual(depth, 5)
            # It is the search `go` runs, so it has the reply to the move it expects, and little about the others
            # (docs/thinking-time.md). That move is the one the same search names on a third engine.
            put(same, game)
            expected = same.go(600_000)
            self.assertEqual(expected.depth, depth)
            game.play(expected.move)
            put(e, game)
            put(fresh, game)
            warm, cold = e.go(FOREVER, depth - 1), fresh.go(FOREVER, depth - 1)
            self.assertLess(warm.nodes * 5, cold.nodes, f"after {expected.move}: {warm.nodes} against {cold.nodes}")
            self.assertEqual(warm.pondered_nodes, 0, "ponder_wait already reported it")

    def test_the_search_that_ends_it_says_how_far_it_got(self):
        game = middle_game()
        with kept_engine() as e:
            put(e, game)
            e.ponder(FOREVER)
            time.sleep(0.05)
            r = e.go(50_000)
            self.assertGreaterEqual(r.pondered_nodes, 1024)
            self.assertEqual(e.go(50_000).pondered_nodes, 0, "reported once")

    def test_a_command_is_answered_at_once_while_it_runs(self):
        game = middle_game()
        with kept_engine() as e:
            put(e, game)
            e.ponder(FOREVER)
            began = time.perf_counter()
            pos, result = e.state()
            self.assertLess(time.perf_counter() - began, 0.5)
            self.assertEqual(result, "none")
            self.assertIsNone(e.ponder_stop(), "that command already ended it")
            e.ponder(FOREVER)
            began = time.perf_counter()
        self.assertLess(time.perf_counter() - began, 2.0, "quit does not wait for the search to run out")

    def test_its_clock_ends_it(self):
        with kept_engine() as e:
            put(e, middle_game())
            # 100 million positions is some twenty seconds: without the clock this fails, and does not hang.
            e.ponder(100_000_000, max_ms=150)
            began = time.perf_counter()
            nodes, _ = e.ponder_wait()
            self.assertLess(time.perf_counter() - began, 1.5)
            self.assertGreater(nodes, 0)

    def test_it_is_refused_where_its_work_would_be_thrown_away(self):
        with RustEngine() as e:
            e.call("weights playing")  # a table made for each search
            put(e, middle_game())
            with self.assertRaisesRegex(RustEngineError, "tt=2"):
                e.ponder(1000)
            e.call("weights tt=2")
            e.ponder(1000)
            self.assertIsNotNone(e.ponder_wait())


@unittest.skipUnless(available(), "the Rust engine is not built")
class TheComputerUsesBoth(unittest.TestCase):
    def test_it_thinks_ahead_and_the_reply_records_it(self):
        c = Computer(positions=50_000, table_k=0, ponder_ms=5_000)
        try:
            game = middle_game()
            self.assertTrue(c.ponder(game))
            time.sleep(0.05)
            game.play(game.legal_moves()[0])
            move, info = c.choose(game)
            self.assertIn(move, game.legal_moves())
            self.assertGreaterEqual(info["pondered_positions"], 1024)
            self.assertIn("pondered_depth", info)
            _, again = c.choose(game)
            self.assertNotIn("pondered_positions", again, "nothing was thought ahead for this one")
            d = c.describe()
            self.assertEqual((d["position_table_kept"], d["ponder_ms"]), (True, 5_000))
        finally:
            c.close()

    def test_it_does_both_with_several_threads(self):
        c = Computer(positions=10**12, max_ms=200, table_k=0, ponder_ms=5_000, search={"threads": 4})
        try:
            game = middle_game()
            self.assertTrue(c.ponder(game))
            time.sleep(0.1)
            game.play(game.legal_moves()[0])
            began = time.perf_counter()
            move, info = c.choose(game)
            # The thinking on the opponent's time has to stop, helpers and all, before the clock of this move starts.
            self.assertLess(time.perf_counter() - began, 1.0)
            self.assertIn(move, game.legal_moves())
            self.assertGreaterEqual(info["pondered_positions"], 1024)
            self.assertIn("threads: 4", c.weights_reply)
        finally:
            c.close()

    def test_it_can_be_turned_off(self):
        for kw in ({"keep": False}, {"ponder_ms": 0}, {"tt": False}):
            with self.subTest(kw):
                c = Computer(positions=3000, table_k=0, **kw)
                try:
                    game = middle_game()
                    self.assertFalse(c.ponder(game))
                    move, info = c.choose(game)
                    self.assertNotIn("pondered_positions", info)
                    kept = kw == {"ponder_ms": 0}
                    self.assertEqual(c.describe()["position_table_kept"], kept)
                    self.assertIn("tt: 2" if kept else "tt: 0" if "tt" in kw else "tt: 1", c.weights_reply)
                    self.assertEqual(c.describe()["ponder_ms"], 0)
                finally:
                    c.close()

    def test_a_position_that_is_gone_is_not_thought_about(self):
        c = Computer(positions=3000, table_k=0)
        try:
            self.assertFalse(c.ponder(middle_game(), still_current=lambda: False))
            self.assertFalse(c.ponder(Game.new(seed=1), still_current=lambda: False))
            c.start()
            self.assertIsNone(c._engine.ponder_stop(), "nothing was started")
        finally:
            c.close()

    def test_it_never_waits_for_a_search_in_flight(self):
        c = Computer(positions=3000, table_k=0)
        try:
            with c._lock:  # as if `choose` were running
                began = time.perf_counter()
                self.assertFalse(c.ponder(middle_game()))
                c.stop_pondering()
                self.assertLess(time.perf_counter() - began, 0.5)
        finally:
            c.close()

    def test_closing_while_it_thinks_is_quick_and_stopping_is_safe_at_any_time(self):
        c = Computer(positions=3000, table_k=0)
        c.stop_pondering()  # no engine yet
        self.assertTrue(c.ponder(middle_game()))
        c.stop_pondering()
        c.stop_pondering()
        self.assertTrue(c.ponder(middle_game()))
        began = time.perf_counter()
        c.close()
        self.assertLess(time.perf_counter() - began, 2.0)


class Thinker:
    """A stand-in opponent that plays the first legal move and writes down when it is told to think ahead or stop."""

    def __init__(self):
        self.log = []

    def describe(self):
        return {"weights": "playing", "weights_detail": "fake", "positions_per_move": 1000, "table": None}

    def choose(self, game):
        self.log.append(("choose", game.plies))
        return game.legal_moves()[0], {"score": 0, "depth": 1, "positions": 1, "verdict": "open", "seconds": 0.0}

    def ponder(self, game, still_current=None):
        self.log.append(("ponder", game.plies, COLOR_NAMES[game.state.turn], still_current is None or still_current()))
        return True

    def stop_pondering(self):
        self.log.append(("stop",))

    def close(self):
        pass


def first_legal(s):
    m = s.state()["legal"][0]
    return s.move(m["card"], m["src"], m["dst"])


class TheSessionSaysWhen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = Thinker()

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, human, mode="computer", seed=3):  # blue moves first on seed 3
        return Session(seed, mode=mode, human=human, computer=self.c, games_dir=Path(self.tmp.name))

    def test_it_thinks_from_the_start_when_the_human_moves_first(self):
        self.session("blue")
        self.assertEqual(self.c.log, [("ponder", 0, "blue", True)])

    def test_it_does_not_think_ahead_on_its_own_move(self):
        s = self.session("red")
        self.assertEqual(self.c.log, [])
        s.computer_move()
        self.assertEqual(self.c.log, [("choose", 0), ("ponder", 1, "red", True)])

    def test_it_thinks_again_after_each_of_its_moves_and_not_after_the_humans(self):
        s = self.session("blue")
        first_legal(s)
        self.assertEqual(self.c.log, [("ponder", 0, "blue", True)], "its own move is next: nothing to start or stop")
        s.computer_move()
        self.assertEqual(self.c.log[1:], [("choose", 1), ("ponder", 2, "blue", True)])

    def test_it_thinks_about_the_position_an_undo_goes_back_to(self):
        s = self.session("blue")
        first_legal(s)
        s.computer_move()
        s.undo()
        self.assertEqual(self.c.log[-1], ("ponder", 0, "blue", True))

    def test_a_new_game_starts_it_or_stops_it(self):
        s = self.session("blue")
        s.new(seed=3, human="red")
        self.assertEqual(len(self.c.log), 1, "the computer moves first in the new game")
        s.new(seed=3, human="blue")
        self.assertEqual(self.c.log[-1], ("ponder", 0, "blue", True))
        s.new(seed=3, mode="two-player")
        self.assertEqual(self.c.log[-1], ("stop",))

    def test_it_stops_when_the_game_ends_on_the_humans_move(self):
        s = self.session("blue")
        while not s.game.over:
            if COLOR_NAMES[s.game.state.turn] == "blue":
                # Take the Master if it can be taken, so the game ends on a human move sooner or later.
                st = s.state()
                master = next(p["sq"] for p in st["pieces"] if p["owner"] == "red" and p["master"])
                m = next((m for m in st["legal"] if m["dst"] == master), st["legal"][0])
                s.move(m["card"], m["src"], m["dst"])
            else:
                s.computer_move()
        if s.game.winner == 1:  # blue, the human, ended it
            self.assertEqual(self.c.log[-1], ("stop",))
        else:
            self.assertEqual(self.c.log[-1][0], "choose", "its own winning move: nothing was started after it")

    def test_a_game_that_changed_in_between_is_told_to_the_computer(self):
        s = self.session("blue")
        asked = []
        self.c.ponder = lambda game, still_current=None: asked.append(still_current)
        first_legal(s)
        s.computer_move()
        self.assertTrue(asked[-1]())
        first_legal(s)
        self.assertFalse(asked[-1](), "the position it was asked about is no longer the game")

    def test_a_computer_that_cannot_think_ahead_is_left_alone(self):
        class Plain:
            describe = Thinker.describe
            choose = Thinker.choose
            log = []
        s = Session(3, mode="computer", human="blue", computer=Plain(), games_dir=Path(self.tmp.name))
        first_legal(s)
        s.computer_move()
        s.undo()


if __name__ == "__main__":
    unittest.main()
