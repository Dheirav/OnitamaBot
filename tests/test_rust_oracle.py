"""The Rust core must agree with the Python engine on everything the rules decide.

These tests drive the real `onitama-engine` binary and compare it with
`onitama/engine.py`, which is the referee. They are skipped (not passed) when
the binary has not been built: run `cargo build --release` inside `rust/` first.
"""
import random
import subprocess
import unittest

from onitama.cards import BLUE, RED, load_deck
from onitama.engine import Game, apply_move, legal_moves, parse_square
from onitama.rustengine import (
    ROOT, RustEngine, RustEngineError, RustPlayer, binary_path, move_text, parse_move, state_text,
)
from tests.test_engine import Repetition, make_state

DECK = load_deck()
BUILT = binary_path() is not None


def python_perft(state, depth):
    """The same count as the Rust `perft`: a move that wins ends its path and is counted once."""
    if depth == 0:
        return 1
    total = 0
    for m in legal_moves(state, DECK):
        nxt, winner = apply_move(state, m)
        total += 1 if (winner is not None or depth == 1) else python_perft(nxt, depth - 1)
    return total


def start_engine(engine, game):
    s = game.state
    engine.new_game(sorted(s.hands[RED]), sorted(s.hands[BLUE]), s.spare, s.turn)


@unittest.skipUnless(BUILT, "build the Rust engine first: cargo build --release in rust/")
class RustAgreesWithPython(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = RustEngine()
        cls.other = RustEngine()  # a second process, used to check `setpos` against `play`

    @classmethod
    def tearDownClass(cls):
        cls.engine.close()
        cls.other.close()

    def test_generated_card_table_is_current(self):
        done = subprocess.run(["python3", str(ROOT / "tools" / "gen_rust_cards.py"), "--check"])
        self.assertEqual(done.returncode, 0, "rust/src/cards_data.rs is out of date: run tools/gen_rust_cards.py")

    def test_move_lists_and_positions_match_through_random_games(self):
        # Plain asserts, not subTests: the first disagreement stops the test with the seed and ply,
        # which is all that is needed to reproduce it, and keeps a broken rule from flooding the report.
        plies = 0
        for seed in range(120):
            rng = random.Random(seed)
            game = Game.new(seed)
            start_engine(self.engine, game)
            while not game.over:
                where = f"seed {seed}, ply {game.plies}"
                theirs, ours = sorted(self.engine.moves()), sorted(move_text(m) for m in game.legal_moves())
                if theirs != ours:
                    self.fail(f"{where}: legal moves differ\n rust-only {sorted(set(theirs) - set(ours))}\n python-only {sorted(set(ours) - set(theirs))}")
                # The incremental game and a fresh `setpos` of the same position must agree too.
                self.other.set_position(game.state)
                if not (self.engine.state()[0] == self.other.state()[0] == state_text(game.state)):
                    self.fail(f"{where}: positions differ\n {self.engine.state()[0]}\n {self.other.state()[0]}\n {state_text(game.state)}")
                move = rng.choice(game.legal_moves())
                game.play(move)
                result = self.engine.play(move)
                if result != (game.result or "none"):
                    self.fail(f"{where}: after {move} rust says {result}, python says {game.result}")
                if self.engine.state()[0] != state_text(game.state):
                    self.fail(f"{where}: after {move} the positions differ\n {self.engine.state()[0]}\n {state_text(game.state)}")
                plies += 1
        self.assertGreater(plies, 3000)

    def test_perft_matches_on_several_deals(self):
        for seed, depth in [(1, 4), (2, 4), (3, 4), (4, 5)]:
            game = Game.new(seed)
            start_engine(self.engine, game)
            for d in range(1, depth + 1):
                with self.subTest(seed=seed, depth=d):
                    self.assertEqual(self.engine.perft(d), python_perft(game.state, d))

    def test_perft_matches_from_midgame_positions(self):
        rng = random.Random(99)
        for seed in range(10, 20):
            game = Game.new(seed)
            for _ in range(rng.randint(4, 12)):
                if game.over:
                    break
                game.play(rng.choice(game.legal_moves()))
            if game.over:
                continue
            self.engine.set_position(game.state)
            with self.subTest(seed=seed, ply=game.plies):
                self.assertEqual(self.engine.perft(3), python_perft(game.state, 3))

    def test_threefold_repetition_ends_the_game_on_the_same_ply(self):
        cycle = Repetition.find_cycle()
        game = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
        start_engine(self.engine, game)
        for m in cycle + cycle:
            game.play(m)
            self.assertEqual(self.engine.play(m), game.result or "none")
        self.assertEqual(game.result, "draw")
        with self.assertRaises(RustEngineError):
            self.engine.play(cycle[0])  # the game is over, no further moves

    def test_a_win_is_reported_and_ends_the_game(self):
        s = make_state(red=["a1", "e1*"], blue=["a3*"], red_hand=("Tiger", "Ox"), blue_hand=("Crane", "Monkey"), spare="Dragon")
        game = Game(s, DECK)
        self.engine.set_position(s)
        move = parse_move("Tiger a1-a3")
        self.assertIn(move, game.legal_moves())
        game.play(move)
        self.assertEqual(self.engine.play(move), "red")
        self.assertEqual(game.result, "red")

    def test_illegal_input_is_an_error_not_a_crash(self):
        game = Game.new(5)
        start_engine(self.engine, game)
        for bad in ["play Tiger a1-a2", "play Nope a1 a2", "play Tiger a1", "play Tiger z9 a1", "frobnicate"]:
            with self.subTest(bad=bad), self.assertRaises(RustEngineError):
                self.engine.call(bad)
        # And the engine is still alive and in the same position afterwards.
        self.assertEqual(sorted(self.engine.moves()), sorted(move_text(m) for m in game.legal_moves()))

    def test_undo_restores_the_position(self):
        game = Game.new(6)
        start_engine(self.engine, game)
        before = self.engine.state()
        self.engine.play(game.legal_moves()[0])
        self.assertNotEqual(self.engine.state(), before)
        self.engine.undo()
        self.assertEqual(self.engine.state(), before)


@unittest.skipUnless(BUILT, "build the Rust engine first: cargo build --release in rust/")
class RustSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = RustEngine()

    @classmethod
    def tearDownClass(cls):
        cls.engine.close()

    def test_the_move_it_returns_is_legal_and_the_answer_is_repeatable(self):
        for seed in range(8):
            game = Game.new(seed)
            start_engine(self.engine, game)
            first = self.engine.go(30_000)
            second = self.engine.go(30_000)
            self.assertIn(first.move, game.legal_moves())
            self.assertEqual(first, second, "same position and budget must give the same reply")
            self.assertLessEqual(first.nodes, 30_001)

    def test_it_finds_a_win_in_one(self):
        s = make_state(red=["a1", "e1*"], blue=["a3*"], red_hand=("Tiger", "Ox"), blue_hand=("Crane", "Monkey"), spare="Dragon")
        self.engine.set_position(s)
        reply = self.engine.go(10_000)
        self.assertEqual(str(reply.move), "Tiger a1-a3")
        self.assertEqual(reply.verdict, "win")

    def test_it_sees_a_forced_loss(self):
        # Blue to move, and red's Master threatens to take blue's Master whatever blue does.
        # Rather than build a hand-made loss, take any position the engine calls lost and confirm it by play:
        # every reply by the loser must allow a win for the other side within the stated depth.
        rng = random.Random(3)
        found = 0
        for seed in range(60):
            game = Game.new(seed)
            for _ in range(rng.randint(10, 40)):
                if game.over:
                    break
                game.play(rng.choice(game.legal_moves()))
            if game.over:
                continue
            self.engine.set_position(game.state)
            reply = self.engine.go(60_000, 6)
            if reply.verdict != "loss":
                continue
            found += 1
            # Whatever the loser plays, the engine (now playing the other side) must have a forced win.
            for m in game.legal_moves():
                g2 = Game(game.state, DECK)
                g2.play(m)
                if g2.over:
                    self.fail(f"engine called a position lost, but {m} wins at once")
                self.engine.set_position(g2.state)
                self.assertEqual(self.engine.go(200_000, 6).verdict, "win", f"seed {seed}, reply {m}")
        self.assertGreater(found, 0, "no lost position turned up to check")

    def test_plays_both_colours_against_a_random_mover_and_does_not_lose(self):
        with RustEngine() as engine:
            player = RustPlayer(engine, nodes=20_000)
            for seed in range(6):
                for engine_side in (RED, BLUE):
                    with self.subTest(seed=seed, engine_side=engine_side):
                        game = Game.new(seed)
                        rng = random.Random(seed)
                        while not game.over:
                            if game.state.turn == engine_side:
                                game.play(player.choose(game))
                            else:
                                game.play(rng.choice(game.legal_moves()))
                        self.assertNotEqual(game.result, ("red", "blue")[1 - engine_side], f"engine lost: {game.log}")


if __name__ == "__main__":
    unittest.main()
