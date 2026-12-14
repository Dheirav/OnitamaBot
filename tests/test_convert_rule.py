"""The stopping rule of tools/convert_test.py, which decides when a play-out is going nowhere.

Its first form stopped four play-outs of docs/convert-run2 that were being won: the computer had swapped a near win
for a far one in its own table and was walking it down. The distances below are from two of those play-outs.
"""
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("convert_test", Path(__file__).resolve().parent.parent / "tools" / "convert_test.py")
convert_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(convert_test)
Progress, NO_PROGRESS, HARD_CAP = convert_test.Progress, convert_test.NO_PROGRESS, convert_test.HARD_CAP


def play(distances, start_plies=0):
    """Feed a play-out's distances (at each of the player's turns) to the rule. Returns (outcome, turns played)."""
    progress = Progress(distances[0])
    for turn in range(1, len(distances)):
        outcome = progress.after(distances[turn - 1], distances[turn], start_plies + 2 * turn)
        if outcome:
            return outcome, turn
    return None, len(distances) - 1


class StoppingRule(unittest.TestCase):
    def test_a_far_win_being_walked_down_is_not_stopped(self):
        # id 2544 of docs/convert-run2: a win in 9, then 21, then a capture into a table win in 65, walked down.
        walked = [9, 21] + list(range(65, 0, -2))
        self.assertEqual(play(walked), (None, len(walked) - 1))
        # id 648: a win in 27 that became a win in 95 on the third move.
        walked = [27, 25, 23] + list(range(95, 0, -2))
        self.assertEqual(play(walked), (None, len(walked) - 1))

    def test_the_old_rule_would_have_stopped_them(self):
        # What went wrong before: 30 moves without getting nearer than the 9 plies of the start.
        walked = [9, 21] + list(range(65, 0, -2))
        nearest, since, stopped = walked[0], 0, None
        for turn, d in enumerate(walked[1:], 1):
            nearest, since = (d, 0) if d < nearest else (nearest, since + 1)
            if since >= NO_PROGRESS:
                stopped = turn
                break
        self.assertEqual(stopped, 30)

    def test_standing_still_is_stopped_after_thirty_moves(self):
        self.assertEqual(play([21] * 100), ("no_progress", NO_PROGRESS))

    def test_a_slower_win_that_never_gets_nearer_is_stopped(self):
        # Nearer once, then 40 moves that hover just above the best it reached, never rising above the move before.
        hover = [41, 39] + [39] * 40
        self.assertEqual(play(hover), ("no_progress", 1 + NO_PROGRESS))

    def test_getting_nearer_starts_the_count_again(self):
        # 29 moves on the spot, one step nearer, 29 more on the spot: slow, but never 30 in a row without progress.
        slow = [61] * 30 + [59] * 30
        self.assertEqual(play(slow), (None, len(slow) - 1))
        self.assertEqual(play(slow + [59]), ("no_progress", len(slow)))

    def test_steady_progress_runs_to_the_end(self):
        down = list(range(141, 0, -2))
        self.assertEqual(play(down), (None, len(down) - 1))

    def test_swapping_wins_for_ever_runs_into_the_cap(self):
        # Up and down for ever: every rise starts a new approach, so only the cap on the plies can end it.
        circles = [21, 19] * 2000
        outcome, turns = play(circles)
        self.assertEqual(outcome, "cap")
        self.assertLessEqual(2 * turns, HARD_CAP)

    def test_the_cap_grows_with_a_far_win_but_not_past_the_hard_cap(self):
        progress = Progress(9)
        self.assertEqual(progress.cap, 150)
        progress.after(9, 141, 2)                      # a win in 9 swapped for the longest win in the tables
        self.assertEqual(progress.cap, 2 + 3 * 141)
        progress.after(141, 255, 4)
        self.assertEqual(progress.cap, 4 + 3 * 255)
        progress.after(255, 400, 990)
        self.assertEqual(progress.cap, HARD_CAP)


if __name__ == "__main__":
    unittest.main()
