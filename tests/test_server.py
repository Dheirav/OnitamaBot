import http.client
import json
import re
import threading
import unittest
from pathlib import Path

from onitama import BLUE, RED, Card, Game, Piece, State, load_deck, parse_square
from onitama.server import Session, WEB, serve

DECK = load_deck()


def make_state(red=(), blue=(), red_hand=("Tiger", "Ox"), blue_hand=("Crane", "Monkey"), spare="Dragon", turn=RED):
    pieces = set()
    for owner, items in ((RED, red), (BLUE, blue)):
        for item in items:
            x, y = parse_square(item[:2])
            pieces.add(Piece(owner, item.endswith("*"), x, y))
    return State(frozenset(pieces), (frozenset(red_hand), frozenset(blue_hand)), spare, turn)


class SessionState(unittest.TestCase):
    def test_state_describes_the_whole_screen(self):
        st = Session(seed=3).state()
        self.assertEqual(st["turn"], "blue")  # the spare, Ox, has a blue stamp
        self.assertEqual(st["firstMover"], "blue")
        self.assertEqual(st["hands"]["red"], ["Dragon", "Monkey"])
        self.assertEqual(st["spare"], "Ox")
        self.assertEqual(len(st["pieces"]), 10)
        self.assertEqual(sum(p["master"] for p in st["pieces"]), 2)
        self.assertEqual(set(st["cards"]), {"Dragon", "Monkey", "Mantis", "Rabbit", "Ox"})
        self.assertEqual(st["history"], [])
        self.assertIsNone(st["last"])
        self.assertEqual((st["repeats"], st["repeatLimit"], st["over"], st["mustPass"]), (1, 3, False, False))

    def test_legal_moves_come_from_the_engine(self):
        s = Session(seed=3)
        st = s.state()
        self.assertEqual(len(st["legal"]), len(s.game.legal_moves()))
        self.assertTrue(all(m["card"] in st["hands"]["blue"] for m in st["legal"]))

    def test_reach_covers_all_five_cards_for_the_player_who_would_use_them(self):
        st = Session(seed=3).state()
        self.assertEqual(set(st["reach"]), set(st["cards"]))
        # Blue to move, so the spare is previewed for blue: Ox from c5 reaches c4 and b5 is a friend.
        ox = {(r["src"], r["dst"]) for r in st["reach"]["Ox"]}
        self.assertIn(("c5", "c4"), ox)
        self.assertNotIn(("c5", "b5"), ox)
        # Red's Dragon is previewed from red's pawns: forward 1 and left 2 from e1 is c2.
        self.assertIn(("e1", "c2"), {(r["src"], r["dst"]) for r in st["reach"]["Dragon"]})

    def test_move_updates_history_and_undo_takes_it_back(self):
        s = Session(seed=3)
        m = s.state()["legal"][0]
        st = s.move(m["card"], m["src"], m["dst"])
        self.assertEqual(st["turn"], "red")
        self.assertEqual(len(st["history"]), 1)
        self.assertEqual(st["history"][0]["side"], "blue")
        self.assertEqual(st["last"], {"src": m["src"], "dst": m["dst"]})
        self.assertEqual(s.undo()["history"], [])

    def test_a_capture_is_named_in_the_record_and_a_win_is_reported(self):
        state = make_state(red=["a1", "e1*"], blue=["a3*"])
        s = Session(game=Game(state, DECK))
        st = s.move("Tiger", "a1", "a3")
        self.assertTrue(st["over"])
        self.assertEqual(st["result"], "red")
        self.assertEqual(st["resultText"], "Red wins: the blue Master was captured.")
        self.assertEqual(st["history"][0]["captured"], "blue Master")
        self.assertEqual(st["legal"], [])
        self.assertTrue(s.undo()["over"] is False)

    def test_must_pass_is_reported(self):
        deck = {"Back": Card("Back", ((-1, 0),), RED), "Left": Card("Left", ((0, -1),), BLUE),
                "C": Card("C", ((1, 0),), RED), "D": Card("D", ((1, 0),), BLUE), "E": Card("E", ((1, 0),), RED)}
        state = make_state(red=["a1*"], blue=["e5*"], red_hand=("Back", "Left"), blue_hand=("C", "D"), spare="E")
        s = Session(game=Game(state, deck))
        self.assertTrue(s.state()["mustPass"])
        st = s.move("Back", None, None)
        self.assertEqual(st["history"][0]["text"], "Back, pass")
        self.assertEqual(st["turn"], "blue")

    def test_bad_requests_are_refused_without_changing_the_game(self):
        from onitama.server import BadRequest
        s = Session(seed=3)
        before = s.state()
        for args in (("Dragon", "a1", "a2"),  # not in blue's hand
                     ("Mantis", "z9", "a1"),  # not a square
                     ("Mantis", "a5", "e1"),  # not a Mantis move
                     (None, None, None)):
            with self.assertRaises(BadRequest):
                s.move(*args)
        with self.assertRaises(BadRequest):
            s.undo()
        self.assertEqual(s.state(), before)

    def test_new_game_with_a_seed_is_repeatable(self):
        s = Session()
        self.assertEqual(s.new(5)["hands"], s.new(5)["hands"])


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = serve(port=0, seed=3)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
        conn.request(method, path, body=data, headers=headers or {"Content-Type": "application/json"})
        res = conn.getresponse()
        payload = res.read()
        conn.close()
        return res.status, res.getheader("Content-Type"), payload

    def test_serves_the_page_and_its_files(self):
        for path, kind in (("/", "text/html"), ("/app.js", "text/javascript"), ("/style.css", "text/css"),
                           ("/img/mat.jpg", "image/jpeg"), ("/img/paper.jpg", "image/jpeg"),
                           ("/img/parchment.jpg", "image/jpeg"), ("/img/card.jpg", "image/jpeg")):
            status, ctype, body = self.call("GET", path)
            # The artwork is only in a private copy. Without it the answer must be a clean "not found".
            if path.startswith("/img/") and not (WEB / path[1:]).is_file():
                self.assertEqual(status, 404, path)
                continue
            self.assertEqual(status, 200, path)
            self.assertTrue(ctype.startswith(kind), (path, ctype))
            self.assertTrue(body)

    def test_only_listed_files_are_served(self):
        for path in ("/../onitama/server.py", "/cards.json", "/onitama/cards.json", "/%2e%2e/engine.py", "/nope",
                     "/img/README.md", "/img/../app.js", "/img/"):
            self.assertEqual(self.call("GET", path)[0], 404, path)

    def test_play_through_the_api(self):
        self.call("POST", "/api/new", {"seed": 3})
        status, _, body = self.call("GET", "/api/state")
        st = json.loads(body)
        self.assertEqual(status, 200)
        m = st["legal"][0]
        status, ctype, body = self.call("POST", "/api/move", {"card": m["card"], "src": m["src"], "dst": m["dst"]})
        self.assertEqual(status, 200)
        self.assertEqual(ctype, "application/json")
        self.assertEqual(len(json.loads(body)["history"]), 1)
        status, _, body = self.call("POST", "/api/undo", {})
        self.assertEqual((status, json.loads(body)["history"]), (200, []))

    def test_errors_are_json_with_a_message(self):
        status, _, body = self.call("POST", "/api/move", {"card": "Dragon", "src": "a1", "dst": "a2"})
        self.assertEqual(status, 400)
        self.assertIn("illegal move", json.loads(body)["error"])
        self.assertEqual(self.call("POST", "/api/move", b"{not json")[0], 400)
        self.assertEqual(self.call("POST", "/api/move", b"[1, 2]")[0], 400)
        self.assertEqual(self.call("POST", "/api/new", {"seed": "x"})[0], 400)
        self.assertEqual(self.call("POST", "/api/new", {"seed": True})[0], 400)
        self.assertEqual(self.call("POST", "/api/undo", {})[0], 400)  # nothing to undo
        self.assertEqual(self.call("POST", "/api/elsewhere", {})[0], 404)

    def test_oversized_bodies_are_refused(self):
        status, _, _ = self.call("POST", "/api/move", b"x" * 5000)
        self.assertEqual(status, 413)

    def test_responses_are_not_cached(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/api/state")
        res = conn.getresponse()
        res.read()
        self.assertEqual(res.getheader("Cache-Control"), "no-store")
        conn.close()


class PageMatchesScript(unittest.TestCase):
    def test_every_element_the_script_looks_up_exists_in_the_page(self):
        js = (WEB / "app.js").read_text()
        html = (WEB / "index.html").read_text()
        ids = set(re.findall(r'\$\("([\w-]+)"\)', js))
        self.assertTrue(ids)
        for i in ids:
            self.assertIn(f'id="{i}"', html, i)


if __name__ == "__main__":
    unittest.main()
