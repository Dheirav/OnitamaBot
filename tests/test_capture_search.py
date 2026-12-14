"""The end of a line of lookahead, seen from outside the engine: the settings reach the search, the computer can be
given one to try, and what the fuller ending announces is true. The logic itself is tested in rust/src/search.rs."""
from __future__ import annotations

import random
import unittest

from onitama.computer import Computer
from onitama.engine import Game
from onitama.rustengine import RustEngine, RustEngineError, binary_path

FOREVER = 4_000_000_000
WIN = 30_000  # the engine's score for a win, less the plies it takes


def position(seed: int) -> Game | None:
    """A position from random play, so some have a Master under attack. None if the game ended on the way."""
    game = Game.new(seed=seed)
    rng = random.Random(seed)
    for _ in range(6 + seed % 12):
        game.play(rng.choice(game.legal_moves()))
        if game.over:
            return None
    return game


def put(engine: RustEngine, game: Game) -> None:
    engine.set_position(game.history()[0][0] if game.log else game.state)
    for _, move in game.history():
        engine.play(move)


@unittest.skipIf(binary_path() is None, "the Rust engine is not built")
class TheEndOfALine(unittest.TestCase):
    def test_the_settings_reach_the_engine_and_a_run_of_six_answers_is_refused(self):
        with RustEngine() as e:
            self.assertIn("qs: 9", e.set_weights(qs=9, evade=2))
            self.assertIn("evade: 2", e.set_weights(tt=1))
            with self.assertRaises(RustEngineError):
                e.set_weights(evade=6)
            self.assertIn("evade: 2", e.set_weights(tt=1), "a refused value changes nothing")

    def test_what_the_fuller_ending_announces_a_plain_search_confirms(self):
        # One move deep, the plain ending leaves these positions open and the fuller one calls a win, because the
        # opponent has no answer to a threat. A search with the plain ending that goes as deep as the announced win
        # has to find it too. (Announced losses are rarer; the test in search.rs has both.)
        announced = 0
        with RustEngine() as plain, RustEngine() as fuller:
            for e, search in ((plain, dict(qs=2, evade=0)), (fuller, dict(qs=9, evade=2))):
                e.use_playing_strength()
                e.set_weights(tt=1, **search)
            for seed in range(300):
                game = position(seed)
                if game is None:
                    continue
                put(plain, game)
                put(fuller, game)
                shallow, said = plain.go(FOREVER, 1), fuller.go(FOREVER, 1)
                plies = WIN - abs(said.score)
                if shallow.verdict != "open" or said.verdict == "open" or plies > 7:
                    continue
                check = plain.go(FOREVER, plies)
                self.assertEqual(check.verdict, said.verdict, f"seed {seed}: {said} against {check}")
                self.assertGreaterEqual(abs(check.score), abs(said.score), f"seed {seed}: it is at least as quick")
                announced += 1
        self.assertGreater(announced, 5)

    def test_the_computer_can_be_given_a_search_setting_to_try(self):
        for search in ({"qs": 2, "evade": 0}, {"qs": 9, "evade": 1}):
            c = Computer(positions=20_000, table_k=0, ponder_ms=0, search=search)
            try:
                d = c.describe()
                self.assertEqual(d["search"], search)
                self.assertIn(f"qs: {search['qs']}", d["weights_detail"])
                self.assertIn(f"evade: {search['evade']}", d["weights_detail"])
            finally:
                c.close()
        plain = Computer(positions=20_000, table_k=0, ponder_ms=0)
        try:
            self.assertNotIn("search", plain.describe(), "what it plays with by default is the engine's own")
        finally:
            plain.close()


if __name__ == "__main__":
    unittest.main()
