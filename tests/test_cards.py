import json
import tempfile
import unittest
from pathlib import Path

from onitama import BLUE, RED, load_deck


class CardData(unittest.TestCase):
    def setUp(self):
        self.deck = load_deck()

    def test_sixteen_cards_with_the_expected_names(self):
        self.assertEqual(
            set(self.deck),
            set("Tiger Dragon Frog Rabbit Crab Elephant Goose Rooster Monkey Mantis Horse Ox Crane Boar Eel Cobra".split()),
        )

    def test_stamp_split_matches_rules_md(self):
        reds = sorted(n for n, c in self.deck.items() if c.stamp == RED)
        self.assertEqual(len(reds), 9)
        self.assertEqual(sum(c.stamp == BLUE for c in self.deck.values()), 7)
        self.assertIn("Frog", reds)  # confirmed red by the user
        self.assertIn("Rabbit", reds)  # official PDF, the print-and-play sheet had it wrong

    def test_known_patterns(self):
        # Tiger and Dragon are shown in the official rulebook text and pictures.
        self.assertEqual(set(self.deck["Tiger"].moves), {(2, 0), (-1, 0)})
        self.assertEqual(set(self.deck["Dragon"].moves), {(1, -2), (1, 2), (-1, -1), (-1, 1)})

    def test_move_counts(self):
        counts = {n: len(c.moves) for n, c in self.deck.items()}
        self.assertEqual(counts["Tiger"], 2)
        for name in ("Dragon", "Elephant", "Goose", "Rooster", "Monkey"):
            self.assertEqual(counts[name], 4, name)
        for name in ("Frog", "Rabbit", "Crab", "Mantis", "Horse", "Ox", "Crane", "Boar", "Eel", "Cobra"):
            self.assertEqual(counts[name], 3, name)

    def test_mirror_pairs_are_mirrors(self):
        left_right = lambda c: {(f, -r) for f, r in c.moves}
        front_back = lambda c: {(-f, r) for f, r in c.moves}
        for a, b in (("Horse", "Ox"), ("Goose", "Rooster"), ("Rabbit", "Frog"), ("Eel", "Cobra")):
            self.assertEqual(left_right(self.deck[a]), set(self.deck[b].moves), (a, b))
        self.assertEqual(front_back(self.deck["Mantis"]), set(self.deck["Crane"].moves))

    def test_tints_follow_the_printed_cards(self):
        from collections import Counter
        self.assertEqual(Counter(c.tint for c in self.deck.values()), Counter(green=8, red=4, blue=4))
        # green cards are exactly the left-right symmetrical ones, as on the real cards
        for name, card in self.deck.items():
            symmetrical = sorted(card.moves) == sorted((f, -r) for f, r in card.moves)
            self.assertEqual(card.tint == "green", symmetrical, name)
        # mirror pairs lean opposite ways
        for a, b in (("Horse", "Ox"), ("Goose", "Rooster"), ("Rabbit", "Frog"), ("Eel", "Cobra")):
            self.assertNotEqual(self.deck[a].tint, self.deck[b].tint, (a, b))

    def test_loader_rejects_bad_files(self):
        def load(cards):
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / "cards.json"
                p.write_text(json.dumps({"cards": cards}))
                return load_deck(p)

        good = {"name": "A", "moves": [[1, 0]], "stamp": "red"}
        load([good])
        with self.assertRaises(ValueError):
            load([good, good])  # duplicate name
        with self.assertRaises(ValueError):
            load([{**good, "stamp": "green"}])
        with self.assertRaises(ValueError):
            load([{**good, "moves": []}])
        with self.assertRaises(ValueError):
            load([{**good, "moves": [[0, 0]]}])
        with self.assertRaises(ValueError):
            load([{**good, "tint": "purple"}])


if __name__ == "__main__":
    unittest.main()
