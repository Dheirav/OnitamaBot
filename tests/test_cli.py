import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from onitama import BLUE, RED, Card, Game, Move, Piece, State, load_deck, parse_square
from onitama.cli import HELP, Style, banner, card_grid, play, screen

DECK = load_deck()
ROOT = Path(__file__).resolve().parent.parent
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def sq(text):
    return parse_square(text)


def make_state(red=(), blue=(), red_hand=("Tiger", "Ox"), blue_hand=("Crane", "Monkey"), spare="Dragon", turn=RED):
    pieces = set()
    for owner, items in ((RED, red), (BLUE, blue)):
        for item in items:
            x, y = sq(item[:2])
            pieces.add(Piece(owner, item.endswith("*"), x, y))
    return State(frozenset(pieces), (frozenset(red_hand), frozenset(blue_hand)), spare, turn)


class Session:
    """Feeds scripted lines to the interface and records what it printed and asked."""

    def __init__(self, *lines):
        self.lines, self.prompts, self.out = list(lines), [], []

    def read(self, prompt):
        self.prompts.append(prompt)
        if not self.lines:
            raise EOFError
        return self.lines.pop(0)

    def write(self, text):
        self.out.append(text)

    def run(self, game):
        return play(game, self.read, self.write, Style(False))

    @property
    def text(self):
        return "\n".join(self.out)


def win_state():
    # Red's Student on a1 can take blue's Master on a3 with the Tiger.
    return make_state(red=["a1", "e1*"], blue=["a3*"])


class Rendering(unittest.TestCase):
    def test_card_grids_are_drawn_in_board_orientation_for_each_seat(self):
        self.assertEqual(card_grid(DECK["Tiger"], RED),
                         [". . x . .", ". . . . .", ". . o . .", ". . x . .", ". . . . ."])
        # Blue moves down the screen, so its Tiger is the same card turned upside down.
        self.assertEqual(card_grid(DECK["Tiger"], BLUE),
                         [". . . . .", ". . x . .", ". . o . .", ". . . . .", ". . x . ."])
        self.assertEqual(card_grid(DECK["Dragon"], RED),
                         [". . . . .", "x . . . x", ". . o . .", ". x . x .", ". . . . ."])
        # Rabbit: forward-right 1, right 2, back-left 1. For blue that is down-left, left 2, up-right.
        self.assertEqual(card_grid(DECK["Rabbit"], RED),
                         [". . . . .", ". . . x .", ". . o . x", ". x . . .", ". . . . ."])
        self.assertEqual(card_grid(DECK["Rabbit"], BLUE),
                         [". . . . .", ". . . x .", "x . o . .", ". x . . .", ". . . . ."])

    def test_every_grid_has_the_right_number_of_squares(self):
        for name, card in DECK.items():
            for seat in (RED, BLUE):
                grid = card_grid(card, seat)
                self.assertEqual(sum(row.count("x") for row in grid), len(card.moves), name)
                self.assertEqual(sum(row.count("o") for row in grid), 1)

    def test_screen_is_seven_lines_and_fits_80_columns(self):
        for seed in range(30):
            text = screen(Game.new(seed=seed), Style(False))
            lines = text.split("\n")
            self.assertEqual(len(lines), 7)
            self.assertTrue(all(len(line) <= 80 for line in lines), (seed, max(map(len, lines))))
        for line in HELP.split("\n"):
            self.assertLessEqual(len(line), 80)

    def test_colour_is_only_decoration(self):
        game = Game.new(seed=5)
        plain = screen(game, Style(False))
        coloured = screen(game, Style(True))
        self.assertNotIn("\x1b", plain)
        self.assertIn("\x1b", coloured)
        self.assertEqual(ANSI.sub("", coloured), plain)

    def test_only_the_player_to_move_gets_numbered_cards(self):
        text = screen(Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon"), Style(False))
        self.assertIn("1 Ox", text)
        self.assertIn("2 Tiger", text)
        self.assertNotIn("1 Crane", text)
        self.assertIn("RED to move", text)
        self.assertNotIn("BLUE to move", text)

    def test_banner_explains_who_goes_first(self):
        self.assertIn("The spare card, Ox, has a blue stamp, so blue moves first.", banner(Game.new(seed=3)))


class Playing(unittest.TestCase):
    def test_whole_move_in_one_line_wins_and_the_result_says_how(self):
        s = Session("tiger a1 a3", "quit")
        self.assertEqual(s.run(Game(win_state())), "red")
        self.assertIn("red plays Tiger a1 to a3, capturing the blue Master.", s.text)
        self.assertIn("Red wins: the blue Master was captured.", s.text)

    def test_step_by_step_shows_where_the_pawn_can_go(self):
        s = Session("2", "a1", "a3", "quit")
        game = Game(win_state())
        self.assertEqual(s.run(game), "red")
        self.assertEqual(game.log, [Move("Tiger", sq("a1"), sq("a3"))])
        self.assertTrue(any("which pawn?" in p for p in s.prompts))
        self.assertTrue(any("from a1 to?" in p for p in s.prompts))
        self.assertIn("* can move here    ! can capture here", s.text)
        self.assertRegex(s.text, r"3 !")  # a3 holds the enemy Master, so it is marked as a capture

    def test_liberal_input(self):
        for typed in ("ti a1 a3", "TIGER A1 A3", "tiger a1-a3", "a1a3", "a1 a3", "2 a1 a3"):
            game = Game(win_state())
            Session(typed, "quit").run(game)
            self.assertEqual(game.result, "red", typed)

    def test_errors_say_what_is_wrong_and_what_to_do(self):
        s = Session("9", "f9", "what", "a2", "tiger a1 b3", "tiger a1 a3", "quit")
        game = Game(win_state())
        s.run(game)
        self.assertEqual(game.result, "red")  # it recovered from every mistake
        self.assertIn("There is no card 9. Choose 1 Ox, 2 Tiger.", s.text)
        self.assertIn('"f9" is not a square. Squares run from a1 to e5.', s.text)
        self.assertIn('"what" is not a card or a square.', s.text)
        self.assertIn("a2 is empty. Pick one of your pawns.", s.text)
        self.assertIn("Tiger cannot take the pawn on a1 to b3. It can reach: a3.", s.text)

    def test_enemy_pawn_and_wrong_card_messages(self):
        s = Session("a3", "dragon", "quit")
        s.run(Game(win_state()))
        self.assertIn("a3 holds a blue pawn, not yours.", s.text)
        self.assertIn("Dragon is not in your hand. Your cards: 1 Ox, 2 Tiger.", s.text)

    def test_two_cards_for_the_same_move_asks_which(self):
        s = Session("c2 c3", "boar")
        game = Game(make_state(red=["c2*"], blue=["e5*"], red_hand=("Boar", "Ox")))
        s.run(game)
        self.assertIn("Boar and Ox can both do that. Choose the card.", s.text)
        self.assertEqual(game.log, [Move("Boar", sq("c2"), sq("c3"))])

    def test_back_steps_out_of_a_choice(self):
        s = Session("2", "a1", "back", "back", "back", "tiger a1 a3", "quit")
        game = Game(win_state())
        s.run(game)
        self.assertIn("Nothing to go back to.", s.text)
        self.assertEqual(game.result, "red")

    def test_typing_another_own_pawn_switches_the_pawn(self):
        game = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
        Session("tiger", "a1", "b1", "b3").run(game)
        self.assertEqual(game.log, [Move("Tiger", sq("b1"), sq("b3"))])

    def test_undo(self):
        game = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
        start = game.state
        s = Session("undo", "tiger a1 a3", "undo")
        s.run(game)
        self.assertIn("Nothing to undo yet.", s.text)
        self.assertIn("Took back red's move (Tiger a1-a3). Red to move again.", s.text)
        self.assertEqual(game.state, start)
        self.assertEqual(game.log, [])

    def test_undo_after_the_game_ends_reopens_it(self):
        game = Game(win_state())
        Session("tiger a1 a3", "undo").run(game)
        self.assertFalse(game.over)
        self.assertEqual(game.log, [])

    def test_quit_asks_only_when_a_game_is_in_progress(self):
        fresh = Session("q")
        self.assertIsNone(fresh.run(Game.new(seed=1)))
        self.assertFalse(any("abandon" in p for p in fresh.prompts))

        game = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
        s = Session("tiger a1 a3", "q", "n", "q", "y")
        self.assertIsNone(s.run(game))
        self.assertEqual(sum("abandon" in p for p in s.prompts), 2)
        self.assertEqual(len(game.log), 1)  # answering no kept the game going

    def test_end_of_input_ends_quietly(self):
        self.assertIsNone(Session().run(Game.new(seed=2)))

    def test_forced_pass_still_asks_for_a_card(self):
        deck = {
            "Back": Card("Back", ((-1, 0),), RED), "Left": Card("Left", ((0, -1),), BLUE),
            "C": Card("C", ((1, 0),), RED), "D": Card("D", ((1, 0),), BLUE), "E": Card("E", ((1, 0),), RED),
        }
        state = make_state(red=["a1*"], blue=["e5*"], red_hand=("Back", "Left"), blue_hand=("C", "D"), spare="E")
        game = Game(state, deck)
        s = Session("a1", "1")
        s.run(game)
        self.assertIn("Red has no legal move and must pass, but still swaps a card.", s.text)
        self.assertIn("You have no pawn move this turn. Choose a card to swap.", s.text)
        self.assertIn("red passes and swaps Back.", s.text)
        self.assertEqual(game.log, [Move("Back", None, None)])

    def test_draw_is_announced(self):
        game = Game(win_state(), repetition_limit=1)  # any position counts as a repeat straight away
        s = Session("ox e1 e2", "quit")
        s.run(game)
        self.assertEqual(game.result, "draw")
        self.assertIn("Draw: the same position has now occurred 1 times.", s.text)


class Launcher(unittest.TestCase):
    def test_module_runs_and_plain_text_when_piped(self):
        env = {k: v for k, v in os.environ.items() if k != "NO_COLOR"}
        done = subprocess.run([sys.executable, "-m", "onitama", "--seed", "1"], input="q\n", text=True,
                              capture_output=True, cwd=ROOT, env=env, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Onitama:", done.stdout)
        self.assertNotIn("\x1b", done.stdout)  # not a terminal, so no colour codes


if __name__ == "__main__":
    unittest.main()
