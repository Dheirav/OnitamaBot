"""A turn-by-turn game against the engine for a player that has no terminal session, such as a subagent.

The game lives in a JSON file, so every command is one call and nothing has to stay running.

    agent_game.py new FILE --color red|blue --opp-nodes N [--seed S]   start a game (random deal unless --seed is repeated)
    agent_game.py show FILE                                            the position, the cards and your legal moves
    agent_game.py move FILE "Tiger c1-c3" --why "..."                  play it; the engine replies at once
    agent_game.py threats FILE                                         what the opponent could capture if it were their turn
    agent_game.py report FILE                                          the whole game with the reason given for each move

The reason is required for every move. It is the point of the exercise: the reasons are read afterwards to learn
what a thinking player pays attention to.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from onitama.cards import BLUE, COLOR_NAMES, RED
from onitama.cli import card_grid
from onitama.engine import Game, apply_move, legal_moves, square_name
from onitama.rustengine import RustEngine, parse_move

NAMES = ("red", "blue")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def save(path, data):
    Path(path).write_text(json.dumps(data, indent=1), encoding="utf8")


def rebuild(data) -> Game:
    game = Game.from_cards(data["red"], data["blue"], data["spare"], data["first"])
    for text in data["moves"]:
        game.play(parse_move(text))
    return game


def engine_reply(game: Game, nodes: int):
    with RustEngine() as e:
        first = game.history()[0][0] if game.log else game.state
        e.set_position(first)
        for _, m in game.history():
            e.play(m)
        return e.go(nodes).move


def tag(game: Game, move) -> str:
    """What a move does, so the legal-move list is easy to read."""
    if move.is_pass:
        return "pass"
    state = game.state
    mine = state.turn
    target = next((p for p in state.pieces if p.square == move.dst), None)
    mover = next(p for p in state.pieces if p.square == move.src)
    if target is not None and target.owner != mine:
        return "captures their MASTER (wins)" if target.master else "captures a Student"
    if mover.master and move.dst == (2, 4 if mine == RED else 0):
        return "Master reaches their Temple Arch (wins)"
    return ""


def show(game: Game, data) -> str:
    me = data["agent"]
    s = game.state
    out = []
    out.append(f"You are {NAMES[me].upper()}. Your Master starts on c{1 if me == RED else 5}; "
               f"you win by capturing their Master or by moving YOUR Master onto c{5 if me == RED else 1}. "
               f"Forward for you is toward rank {5 if me == RED else 1}.")
    out.append("")
    out.append(game.render())
    out.append("(R/B = Master, r/b = Student, + = Temple Arch square, empty)")
    out.append("")
    out.append("Cards are drawn on the board exactly as printed above (top = rank 5, left = file a). o is the piece and x are the squares that card moves it to,\nalready turned for the side that holds it, so you can read them straight off the board:")
    for label, names, seat in (("YOUR hand", s.hands[me], me), ("THEIR hand", s.hands[1 - me], 1 - me), ("SPARE (the next card to come in)", [s.spare], None)):
        out.append(f"  {label}:")
        grids = [(n, card_grid(game.deck[n], me if seat is None else seat)) for n in names]
        out.append("    " + "      ".join(f"{n:<9}" for n, _ in grids))
        for i in range(5):
            out.append("    " + "      ".join(g[i] for _, g in grids))
    out.append("")
    if game.over:
        out.append(f"GAME OVER: {game.result}")
    elif s.turn != me:
        out.append("It is not your turn.")
    else:
        out.append("Your legal moves:")
        for m in game.legal_moves():
            t = tag(game, m)
            out.append(f"  {m}" + (f"    <- {t}" if t else ""))
        out.append("When you play a card it goes to the spare slot for the opponent to take later, and you take the current spare.")
    return "\n".join(out)


def cmd_new(a):
    import random
    seed = a.seed if a.seed is not None else random.randrange(10**6)
    g = Game.new(seed)
    s = g.state
    data = {
        "red": sorted(s.hands[RED]), "blue": sorted(s.hands[BLUE]), "spare": s.spare, "first": s.turn,
        "agent": RED if a.color == "red" else BLUE, "opp_nodes": a.opp_nodes, "seed": seed,
        "moves": [], "notes": [],
    }
    game = rebuild(data)
    # If the engine moves first, play that move now.
    if game.state.turn != data["agent"]:
        m = engine_reply(game, a.opp_nodes)
        data["moves"].append(str(m))
        data["notes"].append({"by": "engine", "move": str(m)})
        game = rebuild(data)
    save(a.file, data)
    print(show(game, data))


def cmd_show(a):
    data = load(a.file)
    print(show(rebuild(data), data))


def cmd_threats(a):
    data = load(a.file)
    game = rebuild(data)
    s = game.state
    me = data["agent"]
    # The same position with the opponent to move, only to list what they could take with the hand they hold now.
    import dataclasses
    flipped = dataclasses.replace(s, turn=1 - me)
    lines = []
    for m in legal_moves(flipped, game.deck):
        if m.is_pass:
            continue
        target = next((p for p in flipped.pieces if p.square == m.dst), None)
        mover = next(p for p in flipped.pieces if p.square == m.src)
        if target is not None and target.owner == me:
            lines.append(f"  {m}: takes your {'MASTER' if target.master else 'Student'} on {square_name(m.dst)}")
        elif mover.master and m.dst == (2, 0 if me == RED else 4):
            lines.append(f"  {m}: their Master reaches your Temple Arch")
    print("If it were their turn now, with the cards they hold, they could play:")
    print("\n".join(lines) if lines else "  nothing that captures or wins")


def cmd_move(a):
    data = load(a.file)
    game = rebuild(data)
    me = data["agent"]
    if game.over:
        sys.exit("The game is over. Use report.")
    if game.state.turn != me:
        sys.exit("It is not your turn.")
    if not a.why or len(a.why.split()) < 8:
        sys.exit("Give a reason with --why: what threatens you, what you are setting up, why this card and square.")
    text = a.move.replace(" to ", "-").strip()
    parts = text.split()
    if len(parts) == 3:
        text = f"{parts[0]} {parts[1]}-{parts[2]}"
    try:
        move = parse_move(text[0].upper() + text[1:])
    except Exception:
        sys.exit(f"Could not read {a.move!r}. Write it like: Tiger c1-c3")
    if move not in game.legal_moves():
        sys.exit(f"{a.move!r} is not legal. Run show to see your legal moves.")
    data["moves"].append(str(move))
    data["notes"].append({"by": "agent", "move": str(move), "why": a.why})
    game.play(move)
    if not game.over:
        reply = engine_reply(game, data["opp_nodes"])
        data["moves"].append(str(reply))
        data["notes"].append({"by": "engine", "move": str(reply)})
        game.play(reply)
        print(f"You played {move}. The engine replied {reply}.\n")
    else:
        print(f"You played {move}.\n")
    save(a.file, data)
    print(show(game, data))


def cmd_report(a):
    data = load(a.file)
    game = rebuild(data)
    print(f"deal: red {data['red']}, blue {data['blue']}, spare {data['spare']}; you were {NAMES[data['agent']]}; engine {data['opp_nodes']} positions per move")
    n = 0
    for note in data["notes"]:
        n += 1
        if note["by"] == "engine":
            print(f"{n}. engine: {note['move']}")
        else:
            print(f"{n}. you: {note['move']}\n     why: {note['why']}")
    print(f"result: {game.result if game.over else 'unfinished'}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new"); p.add_argument("file"); p.add_argument("--color", choices=["red", "blue"], required=True)
    p.add_argument("--opp-nodes", type=int, default=100_000); p.add_argument("--seed", type=int); p.set_defaults(f=cmd_new)
    for name, fn in (("show", cmd_show), ("threats", cmd_threats), ("report", cmd_report)):
        p = sub.add_parser(name); p.add_argument("file"); p.set_defaults(f=fn)
    p = sub.add_parser("move"); p.add_argument("file"); p.add_argument("move"); p.add_argument("--why", default=""); p.set_defaults(f=cmd_move)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
