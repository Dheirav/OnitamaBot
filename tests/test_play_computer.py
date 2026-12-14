import http.client
import json
import random
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from unittest import mock

from onitama.computer import Computer, available, deal_of, playing_threads
from onitama.engine import Game, Piece, State
from onitama.games import main as games_main
from onitama.record import Recorder, list_games, load, replay
from onitama.rustengine import RustEngine, RustEngineError
from onitama.server import BadRequest, Session, make_handler, serve


class FirstMoveComputer:
    """A stand-in opponent that always plays the first legal move, so the tests do not depend on the Rust engine."""

    positions = 1000
    table = None

    def __init__(self):
        self.calls = 0
        self.before_reply = None  # a function to run while "thinking", to change the game underneath

    def describe(self):
        return {"weights": "playing", "weights_detail": "fake", "positions_per_move": 1000, "table": None}

    def choose(self, game):
        self.calls += 1
        if self.before_reply:
            self.before_reply()
        return game.legal_moves()[0], {"score": 7, "depth": 3, "positions": 1000, "verdict": "open", "seconds": 0.0}

    def close(self):
        pass


def session(tmp, *, human="red", seed=3, mode="computer", computer=None):
    return Session(seed, mode=mode, human=human, computer=computer or FirstMoveComputer(), games_dir=tmp)


def first_legal(s):
    m = s.state()["legal"][0]
    return s.move(m["card"], m["src"], m["dst"])


class Recording(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_game_is_saved_after_every_move_and_replays_exactly(self):
        s = session(self.dir, human="blue")  # seed 3: blue moves first, so the human opens
        path = self.dir / f"{s.recorder.data['id']}.json"
        self.assertTrue(path.exists(), "the file exists before the first move")
        first_legal(s)
        s.computer_move()
        first_legal(s)
        data = load(path)
        self.assertEqual([m["by"] for m in data["moves"]], ["human", "computer", "human"])
        self.assertEqual([m["n"] for m in data["moves"]], [1, 2, 3])
        self.assertEqual(data["mode"], "computer")
        self.assertEqual(data["human"], "blue")
        self.assertEqual(data["engine"]["positions_per_move"], 1000)
        self.assertEqual(data["moves"][1]["engine"]["depth"], 3)
        self.assertIsNone(data["result"])
        self.assertEqual(replay(data).state, s.game.state, "the saved moves rebuild the exact position")
        self.assertEqual(list(self.dir.glob("*.tmp")), [], "no half-written file is left behind")

    def test_a_take_back_removes_the_moves_but_is_kept_in_the_record(self):
        s = session(self.dir, human="blue")
        first_legal(s)
        s.computer_move()
        undone = [m["move"] for m in s.recorder.data["moves"]]
        s.undo()
        data = load(s.recorder.path)
        self.assertEqual(data["moves"], [])
        self.assertEqual(data["takebacks"][0]["undone"], undone)
        self.assertEqual(data["takebacks"][0]["after_moves"], 0)

    def test_the_result_is_recorded_when_a_game_ends(self):
        s = session(self.dir, mode="two-player")
        while not s.game.over:
            first_legal(s)
            if s.game.plies > 400:
                self.fail("a game of always taking the first move should end well before 400 plies")
        data = load(s.recorder.path)
        self.assertEqual(data["result"], s.game.result)
        self.assertIsNotNone(data["finished"])
        self.assertEqual(replay(data).result, s.game.result)

    def test_nothing_is_written_when_recording_is_off(self):
        Session(3, mode="two-player", games_dir=None)
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_files_that_are_not_games_are_skipped_when_listing(self):
        (self.dir / "junk.json").write_text("not json")
        (self.dir / "other.json").write_text(json.dumps({"format": 99}))
        session(self.dir)
        self.assertEqual(len(list_games(self.dir)), 1)


class AgainstTheComputer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_human_move_shows_at_once_and_the_reply_follows(self):
        s = session(self.dir, human="blue")  # blue to move first on seed 3
        st = s.state()
        self.assertEqual((st["mode"], st["human"], st["engineToMove"]), ("computer", "blue", False))
        after = first_legal(s)
        self.assertTrue(after["engineToMove"], "the page is told to ask for the reply")
        self.assertEqual(len(after["history"]), 1)
        reply = s.computer_move()
        self.assertEqual(len(reply["history"]), 2)
        self.assertFalse(reply["engineToMove"])
        self.assertEqual(reply["engineDepth"], 3)

    def test_the_computer_opens_when_it_has_the_first_move(self):
        s = session(self.dir, human="red")  # seed 3: blue moves first, so the computer does
        self.assertTrue(s.state()["engineToMove"])
        reply = s.computer_move()
        self.assertEqual(reply["history"][0]["side"], "blue")
        self.assertFalse(reply["engineToMove"])

    def test_you_cannot_move_for_the_computer_or_ask_it_to_move_for_you(self):
        s = session(self.dir, human="red")
        m = s.state()["legal"][0]
        with self.assertRaisesRegex(BadRequest, "computer's move"):
            s.move(m["card"], m["src"], m["dst"])
        s.computer_move()
        with self.assertRaisesRegex(BadRequest, "your move"):
            s.computer_move()

    def test_undo_takes_back_your_move_and_the_reply_together(self):
        s = session(self.dir, human="blue")
        first_legal(s)
        s.computer_move()
        first_legal(s)
        s.computer_move()
        st = s.undo()
        self.assertEqual(len(st["history"]), 2)
        self.assertFalse(st["engineToMove"], "it is your move again")
        self.assertEqual(st["turn"], "blue")

    def test_undo_before_the_computer_has_replied_takes_back_only_your_move(self):
        s = session(self.dir, human="blue")
        first_legal(s)
        st = s.undo()
        self.assertEqual(st["history"], [])
        self.assertFalse(st["engineToMove"])

    def test_undo_is_refused_when_only_the_computers_opening_move_has_been_played(self):
        s = session(self.dir, human="red")
        s.computer_move()
        with self.assertRaisesRegex(BadRequest, "nothing to undo"):
            s.undo()
        self.assertEqual(len(s.state()["history"]), 1)

    def test_a_reply_worked_out_for_an_old_position_is_thrown_away(self):
        computer = FirstMoveComputer()
        s = session(self.dir, human="red", computer=computer)
        computer.before_reply = lambda: s.new(5, "computer", "red")  # the player starts a new game while it thinks
        with self.assertRaisesRegex(BadRequest, "changed while the computer was thinking"):
            s.computer_move()
        self.assertEqual(s.state()["history"], [], "the new game did not get the old game's move")

    def test_setup_choices_are_checked(self):
        s = session(self.dir)
        with self.assertRaisesRegex(BadRequest, "mode"):
            s.new(1, "chess", "red")
        with self.assertRaisesRegex(BadRequest, "red, blue or random"):
            s.new(1, "computer", "green")
        with self.assertRaisesRegex(BadRequest, "not available"):
            Session(1, mode="computer", computer=None, games_dir=self.dir)

    def test_random_picks_a_real_colour_and_two_player_has_no_human_colour(self):
        s = session(self.dir)
        for _ in range(10):
            self.assertIn(s.new(None, "computer", "random")["human"], ("red", "blue"))
        st = s.new(1, "two-player", "red")
        self.assertIsNone(st["human"])
        self.assertFalse(st["engineToMove"])
        with self.assertRaisesRegex(BadRequest, "no computer player"):
            s.computer_move()

    def test_the_saved_file_name_is_reported_to_the_page(self):
        s = session(self.dir)
        self.assertEqual(s.state()["recordFile"], f"games/{s.recorder.data['id']}.json")
        self.assertIsNone(Session(3, mode="two-player")  .state()["recordFile"])


class OverHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.session = session(cls.tmp.name, human="blue")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.session))
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def post(self, path, body):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        c.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        r = c.getresponse()
        data = json.loads(r.read())
        c.close()
        return r.status, data

    def test_a_whole_exchange_over_the_api(self):
        status, st = self.post("/api/new", {"seed": 3, "mode": "computer", "human": "blue"})
        self.assertEqual((status, st["human"], st["engineToMove"]), (200, "blue", False))
        m = st["legal"][0]
        status, st = self.post("/api/move", {"card": m["card"], "src": m["src"], "dst": m["dst"]})
        self.assertEqual((status, st["engineToMove"]), (200, True))
        status, st = self.post("/api/computer", {})
        self.assertEqual((status, len(st["history"])), (200, 2))
        status, err = self.post("/api/computer", {})
        self.assertEqual((status, "your move" in err["error"]), (400, True))
        status, err = self.post("/api/new", {"mode": 5})
        self.assertEqual(status, 400)


class SearchThreads(unittest.TestCase):
    def test_the_tested_count_leaves_two_of_the_machine_free(self):
        for cores, threads in ((32, 6), (8, 6), (6, 4), (4, 2), (2, 1), (1, 1), (None, 1)):
            with mock.patch("onitama.computer.os.cpu_count", return_value=cores):
                self.assertEqual(playing_threads(), threads, cores)

    @unittest.skipUnless(available(), "the Rust engine is not built")
    def test_the_web_computer_uses_them_and_a_bare_one_does_not(self):
        for asked, want in ((None, playing_threads()), (2, 2)):
            server = serve(port=0, seed=3, threads=asked)
            try:
                self.assertEqual(server.computer.search, {"threads": want})
            finally:
                server.server_close()
                server.computer.close()
        self.assertEqual(Computer(table_k=0).search, {})


@unittest.skipUnless(available(), "the Rust engine is not built")
class WithTheRealEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        # keep=False: these tests are about one search at a time, and with the table of positions kept between
        # moves a search also depends on the ones before it (tests/test_thinking_time.py covers that).
        self.computer = Computer(positions=30_000, keep=False)

    def tearDown(self):
        self.computer.close()
        self.tmp.cleanup()

    def test_the_reply_is_a_legal_move_and_the_same_every_time(self):
        game = Game.new(seed=3)
        first, info = self.computer.choose(game)
        self.assertIn(first, game.legal_moves())
        self.assertGreaterEqual(info["depth"], 1)
        again, _ = self.computer.choose(game)
        self.assertEqual(first, again)

    def test_the_position_table_is_on_with_a_smaller_budget_so_the_time_is_the_same(self):
        c = Computer(positions=12_000_000)
        try:
            self.assertEqual(c._budget(), 8_050_000)
            self.assertIn("tt: 2", c.describe() and c.weights_reply)  # kept from move to move
            d = c.describe()
            self.assertTrue(d["position_table"])
            self.assertTrue(d["position_table_kept"])
            self.assertEqual(d["positions_per_move"], 12_000_000)
            self.assertEqual(d["positions_searched_per_move"], 8_050_000)
        finally:
            c.close()
        off = Computer(positions=12_000_000, tt=False)
        try:
            self.assertEqual(off._budget(), 12_000_000)
            off.start()
            self.assertIn("tt: 0", off.weights_reply)
            self.assertFalse(off.describe()["position_table"])
        finally:
            off.close()

    def test_a_fitted_evaluation_table_is_used_when_one_is_given_and_recorded(self):
        # A table that only counts pieces, and one that pays the Master 500 a rank to walk up the board. The search
        # must see the difference, or the table is not what it plays with.
        flat = " ".join(["100"] * 25)
        ranks = " ".join(str(500 * (sq // 5)) for sq in range(25))
        with tempfile.TemporaryDirectory() as tmp:
            plain, eager = Path(tmp) / "plain.txt", Path(tmp) / "eager.txt"
            head = f"sq base student full {flat}\nsq base student bare {flat}\n"
            plain.write_text(head + f"sq base master full {flat}\nsq base master bare {flat}\n", encoding="utf8")
            eager.write_text(head + f"sq base master full {ranks}\nsq base master bare {ranks}\n", encoding="utf8")
            game = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
            scores = {}
            for name, path in (("plain", plain), ("eager", eager)):
                c = Computer(positions=3000, table_k=0, pst=path)
                try:
                    d = c.describe()
                    self.assertEqual(d["evaluation_table"], str(path))
                    self.assertIn("pst: Some(Pst(#", d["weights_detail"])
                    self.assertIn("tt: 2", d["weights_detail"])
                    move, info = c.choose(game)
                    scores[name] = (move, info["score"], d["weights_detail"])
                finally:
                    c.close()
            self.assertNotEqual(scores["plain"][2], scores["eager"][2], "two tables must not show the same tag")
            self.assertNotEqual(scores["plain"][1], scores["eager"][1])
            # With nothing said, the computer plays the table compiled into the engine. None is the hand-made weights.
            usual, hand_made = Computer(positions=3000, table_k=0), Computer(positions=3000, table_k=0, pst=None)
            try:
                d = usual.describe()
                self.assertEqual(d["evaluation_table"], "built-in")
                self.assertIn("pst: Some(Pst(#", d["weights_detail"])
                self.assertNotIn(d["weights_detail"], (scores["plain"][2], scores["eager"][2]))
                d = hand_made.describe()
                self.assertIsNone(d["evaluation_table"])
                self.assertIn("pst: None", d["weights_detail"])
                self.assertNotEqual(usual.choose(game)[1]["score"], hand_made.choose(game)[1]["score"])
            finally:
                usual.close()
                hand_made.close()

    def test_a_table_that_cannot_be_loaded_is_an_error_and_not_a_silent_fallback(self):
        with RustEngine() as e:
            with self.assertRaises(RustEngineError):
                e.use_pst("/nonexistent/table.txt")
            with self.assertRaises(RustEngineError):
                e.use_pst("/tmp/a path with spaces.txt")
            self.assertIn("pst: Some", e.use_pst("built-in"))
            self.assertIn("pst: None", e.use_pst(None))

    def test_a_search_with_the_position_table_looks_at_about_two_thirds_of_the_positions(self):
        # The scaled budget has to reach the engine, not only the record: 300,000 becomes about 201,000.
        game = Game.new(seed=3)
        counts = {}
        for tt in (True, False):
            c = Computer(positions=300_000, tt=tt, table_k=0)
            try:
                counts[tt] = c.choose(game)[1]["positions"]
            finally:
                c.close()
        self.assertLess(counts[True], 230_000)
        self.assertGreater(counts[False], 290_000)

    def test_closing_the_computer_ends_a_table_build_that_is_still_running(self):
        # The default table takes about 40 s to build. A script that played one game after another used to leave each
        # build running (close waited 30 s and moved on), and they piled up until the machine was overloaded.
        c = Computer(positions=3000, table_k=3)
        game = Game.new(seed=3)
        c.choose(game)  # starts the build in its own engine process
        for _ in range(100):  # wait for the builder to register itself
            with c._tables_lock:
                if c._builders:
                    break
            time.sleep(0.05)
        builders = list(c._builders)
        self.assertEqual(len(builders), 1)
        began = time.perf_counter()
        c.close()
        self.assertLess(time.perf_counter() - began, 10, "close waited for the build instead of ending it")
        self.assertIsNotNone(builders[0]._proc.poll(), "the builder process is still running")
        self.assertEqual(c._tables, {})  # nothing half built is kept

    def test_it_plays_at_the_better_strength_and_records_how(self):
        d = self.computer.describe()
        self.assertEqual(d["weights"], "playing")
        self.assertIn("qs: 9", d["weights_detail"])
        self.assertIn("evade: 2", d["weights_detail"])
        self.assertIn("atk_master: 40", d["weights_detail"])

    def test_a_full_game_against_it_is_saved_and_replays(self):
        s = Session(7, mode="computer", human="red", computer=self.computer, games_dir=self.dir)
        for _ in range(200):
            if s.game.over:
                break
            if s.state()["engineToMove"]:
                s.computer_move()
            else:
                first_legal(s)
        self.assertTrue(s.game.over, "a game against the engine, playing the first legal move, ends")
        data = load(s.recorder.path)
        self.assertEqual(data["result"], s.game.result)
        self.assertEqual(replay(data).state, s.game.state)
        self.assertTrue(any(m["by"] == "computer" for m in data["moves"]))

    def test_the_clock_stops_a_search_that_would_otherwise_run_far_too_long(self):
        slow = Computer(positions=10**12, max_ms=300)  # a budget no machine could finish
        try:
            game = Game.new(seed=3)
            move, info = slow.choose(game)
        finally:
            slow.close()
        self.assertIn(move, game.legal_moves())
        self.assertLess(info["seconds"], 0.9, "stopped by the 300 ms clock, with room for slow startup")
        self.assertGreaterEqual(info["depth"], 1)

    def test_the_clock_is_recorded_with_the_opponent(self):
        self.assertEqual(self.computer.describe()["max_ms"], 1400)

    def test_the_computer_restarts_if_its_process_dies(self):
        game = Game.new(seed=3)
        self.computer.choose(game)
        self.computer._engine._proc.kill()
        self.computer._engine._proc.wait()
        move, _ = self.computer.choose(game)
        self.assertIn(move, game.legal_moves())


DEAL = ["Tiger", "Ox", "Crane", "Monkey", "Dragon"]


def random_endgame(rng):
    """A position with a Master each and perhaps a Student each, cards dealt at random from DEAL."""
    sq = rng.sample(range(25), 4)
    piece = lambda owner, master, s: Piece(owner, master, s % 5, s // 5)
    pieces = {piece(0, True, sq[0]), piece(1, True, sq[1])}
    if rng.random() < 0.7:
        pieces.add(piece(0, False, sq[2]))
    if rng.random() < 0.7:
        pieces.add(piece(1, False, sq[3]))
    cards = DEAL[:]
    rng.shuffle(cards)
    return State(frozenset(pieces), (frozenset(cards[:2]), frozenset(cards[2:4])), cards[4], rng.choice([0, 1]))


def a_long_forced_result(minimum_plies=15):
    """A position, the same every run, that the 2-piece table says is decided but only after many plies."""
    rng = random.Random(5)
    with RustEngine() as e:
        e.new_game(DEAL[:2], DEAL[2:4], DEAL[4])
        e.build_table(2)
        for _ in range(5000):
            s = random_endgame(rng)
            if any(p.master and p.x == 2 and p.y == (4 if p.owner == 0 else 0) for p in s.pieces):
                continue  # a Master already on the arch it is walking to
            e.set_position(s)
            kind, plies = e.probe().split()
            if kind in ("win", "loss") and int(plies) >= minimum_plies:
                return Game(s)
    raise AssertionError("no such position found")


@unittest.skipUnless(available(), "the Rust engine is not built")
class WithTheDealTable(unittest.TestCase):
    """The small table built for each deal while the game goes on."""

    def setUp(self):
        self.made = []

    def tearDown(self):
        for c in self.made:
            c.close()

    def computer(self, **kw):
        c = Computer(positions=3000, **kw)
        self.made.append(c)
        return c

    def test_the_engine_builds_saves_and_reloads_a_table_for_its_deal(self):
        with tempfile.TemporaryDirectory() as tmp, RustEngine() as a, RustEngine() as b:
            a.new_game(DEAL[:2], DEAL[2:4], DEAL[4])
            self.assertIn("table k 2 states 9954000", a.build_table(2))
            a.save_table(Path(tmp) / "t.bin")
            b.load_table(Path(tmp) / "t.bin")
            rng = random.Random(1)
            for _ in range(60):
                s = random_endgame(rng)
                try:
                    a.set_position(s)
                    b.set_position(s)
                except Exception:
                    continue
                self.assertEqual(a.probe(), b.probe())

    def test_a_table_lets_a_shallow_search_see_a_long_forced_result(self):
        game = a_long_forced_result()
        with_table = self.computer(table_k=2)
        with_table.choose(game)  # starts the build
        self.assertTrue(with_table.wait_for_table(game))
        _, info = with_table.choose(game)
        _, plain_info = self.computer(table_k=0).choose(game)
        self.assertTrue(info["table"])
        self.assertIn(info["verdict"], ("win", "loss"))
        self.assertEqual((plain_info["verdict"], plain_info["table"]), ("open", False), "a 3,000-position search cannot see it")

    def test_a_search_asked_for_before_the_table_is_ready_is_not_held_up(self):
        c = self.computer(table_k=2)
        game = Game.new(seed=3)
        began = time.perf_counter()
        _, info = c.choose(game)
        self.assertLess(time.perf_counter() - began, 0.7, "the build runs in the background")
        self.assertFalse(info["table"])
        self.assertTrue(c.wait_for_table(game))
        self.assertTrue(c.choose(game)[1]["table"])

    def test_another_deal_does_not_use_the_old_deals_table(self):
        c = self.computer(table_k=2)
        a, b = Game.new(seed=3), Game.new(seed=4)
        self.assertNotEqual(deal_of(a), deal_of(b))
        c.choose(a)
        c.wait_for_table(a)
        self.assertTrue(c.choose(a)[1]["table"])
        self.assertFalse(c.choose(b)[1]["table"], "the old table is dropped, not applied to a different deal")
        c.wait_for_table(b)
        self.assertTrue(c.choose(b)[1]["table"])
        self.assertTrue(c.choose(a)[1]["table"], "and the first deal's table is still there")

    def test_no_table_is_built_when_it_is_switched_off_or_a_file_is_given(self):
        off = self.computer(table_k=0)
        self.assertFalse(off.choose(Game.new(seed=3))[1]["table"])
        self.assertEqual(off._building, {})
        with tempfile.TemporaryDirectory() as tmp, RustEngine() as e:
            game = Game.new(seed=3)
            deal = deal_of(game)
            e.new_game(deal[:2], deal[2:4], deal[4])
            e.build_table(1)
            e.save_table(Path(tmp) / "k1.bin")
            given = self.computer(table=Path(tmp) / "k1.bin")
            self.assertTrue(given.choose(game)[1]["table"])
            self.assertEqual(given._building, {})

    def test_the_default_table_is_three_pieces_a_side_without_the_3v3_slice(self):
        # The one slow test here: the real default, so a build of about a minute.
        game = a_long_forced_result()
        c = self.computer()
        self.assertEqual((c.table_k, c.table_max_total), (3, 5))
        c.choose(game)
        self.assertTrue(c.wait_for_table(game, timeout=300))
        self.assertIn(c.choose(game)[1]["verdict"], ("win", "loss"))
        size = next(Path(c._dir.name).iterdir()).stat().st_size
        self.assertGreater(size, 200_000_000, "all the slices up to 3 against 2")
        self.assertLess(size, 250_000_000, "a table with 3v3 in it would be about 1.17 GB")
        self.assertIn("3 pieces a side, at most 5 in all", c.describe()["table"])

    def test_the_table_comes_back_after_the_engine_process_restarts(self):
        game = a_long_forced_result()  # only a loaded table can show a forced result this far off at 3,000 positions
        c = self.computer(table_k=2)
        c.choose(game)
        c.wait_for_table(game)
        self.assertIn(c.choose(game)[1]["verdict"], ("win", "loss"))
        c._engine._proc.kill()
        c._engine._proc.wait()
        _, info = c.choose(game)
        self.assertTrue(info["table"])
        self.assertIn(info["verdict"], ("win", "loss"), "the new engine process was given the table again")

    def test_closing_removes_the_temporary_tables_and_the_record_says_how_the_opponent_played(self):
        c = self.computer(table_k=2)
        game = Game.new(seed=3)
        c.choose(game)
        c.wait_for_table(game)
        folder = Path(c._dir.name)
        self.assertTrue(any(folder.iterdir()))
        self.assertIn("2 pieces a side", c.describe()["table"])
        c.close()
        self.assertFalse(folder.exists())


class ReadingSavedGames(unittest.TestCase):
    def test_list_and_show(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = session(tmp, human="blue")
            first_legal(s)
            s.computer_move()
            out = StringIO()
            with redirect_stdout(out):
                games_main(["--dir", tmp])
                games_main(["--dir", tmp, "show", "1"])
                games_main(["--dir", tmp, "show", "1", "--at", "0"])
            text = out.getvalue()
            self.assertIn("computer", text)
            self.assertIn("unfinished", text)
            self.assertIn("[computer: depth 3", text)
            self.assertIn("Board after move 0:", text)
            self.assertIn("Board after move 2:", text)


if __name__ == "__main__":
    unittest.main()
