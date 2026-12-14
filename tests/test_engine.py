import random
import unittest
from collections import deque

from onitama import (BLUE, RED, Card, Game, Move, Piece, State, apply_move, legal_moves,
                     load_deck, parse_square, square_name)

DECK = load_deck()


def sq(text):
    return parse_square(text)


def make_state(red=(), blue=(), red_hand=("Tiger", "Ox"), blue_hand=("Crane", "Monkey"),
               spare="Dragon", turn=RED):
    """Build any position. Pieces are "c1" for a Student or "c1*" for a Master."""
    pieces = set()
    for owner, items in ((RED, red), (BLUE, blue)):
        for item in items:
            x, y = sq(item[:2])
            pieces.add(Piece(owner, item.endswith("*"), x, y))
    return State(frozenset(pieces), (frozenset(red_hand), frozenset(blue_hand)), spare, turn)


def game_from(state, deck=DECK):
    return Game(state, deck)


class Setup(unittest.TestCase):
    def test_official_diagram_setup(self):
        # Official diagram: Player 1 has Tiger and Ox, Player 2 has Crane and Monkey,
        # the spare is Dragon and its stamp is red, so red goes first.
        g = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
        self.assertEqual(g.state.turn, RED)
        reds = {p.square: p for p in g.state.pieces if p.owner == RED}
        blues = {p.square: p for p in g.state.pieces if p.owner == BLUE}
        self.assertEqual(sorted(reds), [(x, 0) for x in range(5)])
        self.assertEqual(sorted(blues), [(x, 4) for x in range(5)])
        self.assertTrue(reds[sq("c1")].master and blues[sq("c5")].master)
        self.assertEqual(sum(p.master for p in g.state.pieces), 2)

    def test_first_player_comes_from_the_spare_stamp(self):
        blue_stamped = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Crab")
        self.assertEqual(blue_stamped.state.turn, BLUE)

    def test_random_deal_uses_five_different_cards_and_is_repeatable(self):
        a, b = Game.new(seed=7), Game.new(seed=7)
        self.assertEqual(a.state, b.state)
        s = a.state
        cards = [*s.hands[RED], *s.hands[BLUE], s.spare]
        self.assertEqual(len(set(cards)), 5)
        self.assertEqual(s.turn, DECK[s.spare].stamp)

    def test_bad_setups_are_rejected(self):
        with self.assertRaises(ValueError):
            Game.from_cards(["Tiger", "Ox"], ["Tiger", "Monkey"], "Dragon")
        with self.assertRaises(ValueError):
            Game.from_cards(["Tiger"], ["Crane", "Monkey"], "Dragon")


class Movement(unittest.TestCase):
    def test_opening_moves_for_red(self):
        g = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
        moves = g.legal_moves()
        # Tiger: forward 2 from all five pawns. Ox: forward 1 from all five,
        # while its sideways step lands on a friend or off the edge.
        self.assertEqual(len(moves), 10)
        self.assertTrue(all(m.src[1] == 0 for m in moves))
        self.assertIn(Move("Tiger", sq("a1"), sq("a3")), moves)
        self.assertIn(Move("Ox", sq("e1"), sq("e2")), moves)

    def test_blue_reads_cards_from_its_own_side(self):
        g = Game.from_cards(["Ox", "Crab"], ["Tiger", "Horse"], "Dragon", first=BLUE)
        self.assertIn(Move("Tiger", sq("a5"), sq("a3")), g.legal_moves())  # forward is down the board

    def test_sideways_offsets_flip_for_blue(self):
        # Ox is forward 1, right 1, back 1.
        red = make_state(red=["c3*"], blue=["a5*"], red_hand=("Ox", "Tiger"))
        blue = make_state(red=["a1*"], blue=["c3*"], blue_hand=("Ox", "Crab"), turn=BLUE)
        self.assertEqual({m.dst for m in legal_moves(red, DECK) if m.card == "Ox" and m.src == sq("c3")},
                         {sq("c4"), sq("d3"), sq("c2")})
        self.assertEqual({m.dst for m in legal_moves(blue, DECK) if m.card == "Ox" and m.src == sq("c3")},
                         {sq("c2"), sq("b3"), sq("c4")})

    def test_jumping_over_pawns_is_allowed(self):
        s = make_state(red=["a1", "e1*"], blue=["a2", "e5*"], red_hand=("Tiger", "Ox"))
        jump = Move("Tiger", sq("a1"), sq("a3"))
        self.assertIn(jump, legal_moves(s, DECK))
        after, winner = apply_move(s, jump)
        self.assertIn(sq("a2"), {p.square for p in after.pieces if p.owner == BLUE})  # not captured
        self.assertIsNone(winner)

    def test_cannot_land_on_own_pawn_or_leave_the_board(self):
        s = make_state(red=["a1", "a3", "e1*"], blue=["e5*"], red_hand=("Tiger", "Ox"))
        moves = legal_moves(s, DECK)
        self.assertNotIn(Move("Tiger", sq("a1"), sq("a3")), moves)
        self.assertFalse(any(m.dst and not (0 <= m.dst[0] < 5 and 0 <= m.dst[1] < 5) for m in moves))

    def test_landing_on_an_enemy_captures_it(self):
        s = make_state(red=["a1", "e1*"], blue=["a3", "e5*"], red_hand=("Tiger", "Ox"))
        after, winner = apply_move(s, Move("Tiger", sq("a1"), sq("a3")))
        self.assertEqual(sum(p.owner == BLUE for p in after.pieces), 1)
        self.assertIsNone(winner)  # a Student is not the Master


class WinningAndEdgeCases(unittest.TestCase):
    def play_one(self, state, move):
        g = game_from(state)
        g.play(move)
        return g

    def test_student_capturing_the_master_wins(self):
        g = self.play_one(make_state(red=["a1", "e1*"], blue=["a3*"]), Move("Tiger", sq("a1"), sq("a3")))
        self.assertEqual(g.result, "red")

    def test_master_capturing_the_master_wins(self):
        s = make_state(red=["c2*"], blue=["c3*"], red_hand=("Ox", "Tiger"))
        g = self.play_one(s, Move("Ox", sq("c2"), sq("c3")))
        self.assertEqual(g.result, "red")

    def test_master_on_the_enemy_arch_wins_for_each_colour(self):
        red = self.play_one(make_state(red=["c4*"], blue=["a5"], red_hand=("Ox", "Tiger")),
                            Move("Ox", sq("c4"), sq("c5")))
        self.assertEqual(red.result, "red")
        blue = self.play_one(make_state(red=["a1"], blue=["c2*"], blue_hand=("Ox", "Crab"), turn=BLUE),
                             Move("Ox", sq("c2"), sq("c1")))
        self.assertEqual(blue.result, "blue")

    def test_student_on_the_enemy_arch_does_not_win(self):
        s = make_state(red=["c4", "a1*"], blue=["e5*"], red_hand=("Ox", "Tiger"))
        g = self.play_one(s, Move("Ox", sq("c4"), sq("c5")))
        self.assertIsNone(g.result)

    def test_master_standing_on_its_own_arch_can_be_captured(self):
        s = make_state(red=["c3"], blue=["c5*"], red_hand=("Tiger", "Ox"))
        g = self.play_one(s, Move("Tiger", sq("c3"), sq("c5")))
        self.assertEqual(g.result, "red")

    def test_nothing_stops_you_moving_into_danger(self):
        # No check rule: every on-board, non-friendly landing is legal, even one next to the enemy Master.
        s = make_state(red=["a1*"], blue=["c3*"], red_hand=("Ox", "Tiger"))
        self.assertIn(Move("Ox", sq("a1"), sq("a2")), legal_moves(s, DECK))

    def test_no_moves_after_the_game_ends_and_no_playing_on(self):
        g = self.play_one(make_state(red=["a1", "e1*"], blue=["a3*"]), Move("Tiger", sq("a1"), sq("a3")))
        self.assertEqual(g.legal_moves(), [])
        with self.assertRaises(ValueError):
            g.play(Move("Ox", sq("e1"), sq("e2")))


class CardExchange(unittest.TestCase):
    def test_used_card_becomes_the_spare_and_the_mover_takes_the_old_spare(self):
        g = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
        g.play(Move("Tiger", sq("a1"), sq("a3")))
        self.assertEqual(g.state.hands[RED], frozenset({"Ox", "Dragon"}))
        self.assertEqual(g.state.spare, "Tiger")
        self.assertEqual(g.state.hands[BLUE], frozenset({"Crane", "Monkey"}))
        self.assertEqual(g.state.turn, BLUE)
        blue_move = next(m for m in g.legal_moves() if m.card == "Crane")
        g.play(blue_move)
        self.assertEqual(g.state.hands[BLUE], frozenset({"Monkey", "Tiger"}))  # blue takes red's used card
        self.assertEqual(g.state.spare, "Crane")

    def test_illegal_plays_are_refused(self):
        g = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
        with self.assertRaises(ValueError):
            g.play(Move("Dragon", sq("a1"), sq("a2")))  # card not in hand
        with self.assertRaises(ValueError):
            g.play(Move("Tiger", sq("a1"), sq("a4")))  # not a Tiger move
        with self.assertRaises(ValueError):
            g.play(Move("Tiger", sq("a5"), sq("a3")))  # not your pawn


class Passing(unittest.TestCase):
    # A tiny deck where red's only pawn, in its corner, has no legal move.
    deck = {
        "Back": Card("Back", ((-1, 0),), RED),
        "Left": Card("Left", ((0, -1),), BLUE),
        "C": Card("C", ((1, 0),), RED),
        "D": Card("D", ((1, 0),), BLUE),
        "E": Card("E", ((1, 0),), RED),
    }

    def stuck_game(self):
        s = make_state(red=["a1*"], blue=["e5*"], red_hand=("Back", "Left"), blue_hand=("C", "D"), spare="E")
        return Game(s, self.deck)

    def test_pass_is_offered_only_when_there_is_no_legal_move(self):
        moves = self.stuck_game().legal_moves()
        self.assertEqual(moves, [Move("Back", None, None), Move("Left", None, None)])
        self.assertTrue(all(m.is_pass for m in moves))
        # And never in the normal opening position.
        opening = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
        self.assertFalse(any(m.is_pass for m in opening.legal_moves()))

    def test_passing_still_swaps_a_card_and_moves_no_pawn(self):
        g = self.stuck_game()
        pieces = g.state.pieces
        g.play(Move("Back", None, None))
        self.assertEqual(g.state.pieces, pieces)
        self.assertEqual(g.state.hands[RED], frozenset({"Left", "E"}))
        self.assertEqual(g.state.spare, "Back")
        self.assertEqual(g.state.turn, BLUE)


class Undo(unittest.TestCase):
    def test_undo_restores_everything(self):
        g = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
        start = g.state
        move = g.legal_moves()[0]
        g.play(move)
        self.assertEqual(g.undo(), move)
        self.assertEqual(g.state, start)
        self.assertEqual((g.plies, g.log, g.winner, g.draw), (0, [], None, False))
        self.assertEqual(g.seen[start], 1)
        g.play(move)  # and the game carries on as if nothing happened
        self.assertEqual(g.plies, 1)

    def test_undo_reopens_a_won_game(self):
        g = game_from(make_state(red=["a1", "e1*"], blue=["a3*"]))
        g.play(Move("Tiger", sq("a1"), sq("a3")))
        self.assertTrue(g.over)
        g.undo()
        self.assertFalse(g.over)
        self.assertEqual(g.legal_moves(), legal_moves(g.state, DECK))

    def test_undo_reopens_a_drawn_game_and_keeps_the_counts_right(self):
        g = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon", repetition_limit=2)
        a = g.legal_moves()[0]
        g.play(a)
        position = g.state
        # Force a draw by pretending this position was already seen once before.
        g.seen[position] += 1
        g.undo()
        g.play(a)
        self.assertTrue(g.draw)
        g.undo()
        self.assertFalse(g.draw)
        self.assertEqual(g.seen[position], 1)

    def test_nothing_to_undo_at_the_start(self):
        with self.assertRaises(ValueError):
            Game.new(seed=1).undo()


class Repetition(unittest.TestCase):
    @staticmethod
    def find_cycle():
        """Shortest legal line, moving only one Student per side and never capturing, that returns to the start."""
        start = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon").state
        runner = {RED: sq("a1"), BLUE: sq("e5")}
        queue, parent = deque([(start, runner[RED], runner[BLUE])]), {}
        seen = {queue[0]}
        while queue:
            node = queue.popleft()
            state, r_red, r_blue = node
            me = state.turn
            occupied = {p.square for p in state.pieces}
            for m in legal_moves(state, DECK):
                if m.src != (r_red, r_blue)[me] or m.dst in occupied:
                    continue
                nxt, _ = apply_move(state, m)
                nrun = (m.dst, r_blue) if me == RED else (r_red, m.dst)
                nnode = (nxt, *nrun)
                if nxt == start:
                    path = [m]
                    while node in parent:
                        node, mv = parent[node]
                        path.append(mv)
                    return list(reversed(path))
                if nnode not in seen:
                    seen.add(nnode)
                    parent[nnode] = (node, m)
                    queue.append(nnode)
        return None

    def test_threefold_repetition_is_a_draw(self):
        cycle = self.find_cycle()
        self.assertIsNotNone(cycle)
        g = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon")
        start = g.state
        for m in cycle:
            g.play(m)
        # Back to the identical position (pawns, both hands, spare, turn) for the second time.
        self.assertEqual(g.state, start)
        self.assertEqual(g.seen[start], 2)
        self.assertFalse(g.over)
        for i, m in enumerate(cycle):
            self.assertFalse(g.over, f"ended early at step {i}")
            g.play(m)
        self.assertTrue(g.draw)
        self.assertEqual(g.result, "draw")
        self.assertEqual(g.plies, 2 * len(cycle))

    def test_same_pawns_with_different_cards_is_a_different_position(self):
        a = make_state(red=["a1*"], blue=["e5*"], spare="Dragon")
        b = make_state(red=["a1*"], blue=["e5*"], spare="Crab")
        self.assertNotEqual(a, b)


class RandomPlay(unittest.TestCase):
    def test_random_games_keep_their_invariants_and_end(self):
        for seed in range(40):
            rng = random.Random(seed)
            g = Game.new(seed=seed)
            for _ in range(5000):
                if g.over:
                    break
                s = g.state
                self.assertEqual(len(s.hands[RED]), 2)
                self.assertEqual(len(s.hands[BLUE]), 2)
                self.assertEqual(len({*s.hands[RED], *s.hands[BLUE], s.spare}), 5)
                squares = [p.square for p in s.pieces]
                self.assertEqual(len(squares), len(set(squares)), "two pawns on one square")
                for owner in (RED, BLUE):
                    self.assertEqual(sum(p.owner == owner and p.master for p in s.pieces), 1)
                moves = g.legal_moves()
                self.assertTrue(moves)
                g.play(rng.choice(moves))
            self.assertTrue(g.over, f"seed {seed} did not finish")


class Helpers(unittest.TestCase):
    def test_square_names_round_trip(self):
        for x in range(5):
            for y in range(5):
                self.assertEqual(parse_square(square_name((x, y))), (x, y))
        self.assertEqual(str(Move("Tiger", sq("a1"), sq("a3"))), "Tiger a1-a3")
        self.assertEqual(str(Move("Tiger", None, None)), "Tiger pass")
        with self.assertRaises(ValueError):
            parse_square("f1")

    def test_render_shows_board_hands_and_turn(self):
        text = Game.from_cards(["Tiger", "Ox"], ["Crane", "Monkey"], "Dragon").render()
        self.assertIn("R", text)
        self.assertIn("B", text)
        self.assertIn("spare: Dragon", text)
        self.assertIn("to move: red", text)


if __name__ == "__main__":
    unittest.main()
