"""Second reading of a run of tools/convert_test.py, for what its report cannot show.

1. The first move of a play-out is made by an engine that has just been started. Until 14 Dec 2026 the engine
   started its clock before it set up its 96 MB position table, so on a busy machine the first move was sometimes
   searched only a few plies deep (docs/conversion-test.md, part 2). The first moves are counted apart from the
   later ones here, so that a cold start shows if it ever costs depth again.
2. The play-outs that the stopping rule ended, with what they were doing when it did.
3. With --against OTHER_DIR: the same positions in another run, position by position.

docs/convert-run2/breakdown.py is the copy that made that run's numbers and is kept as it was.

Usage: python3 -I tools/convert_breakdown.py DIR [--against OTHER_DIR]
"""
import collections, glob, json, math, statistics as st, sys

d = sys.argv[1]
against = sys.argv[sys.argv.index('--against') + 1] if '--against' in sys.argv else None
rows = [json.loads(line) for f in sorted(glob.glob(f"{d}/results-*.jsonl")) for line in open(f)]
threw = lambda s: s["after"].split()[0] in ("draw", "win")
won = lambda r: r["outcome"] == "converted"
SHALLOW = 6  # later moves with an open result reach 12 plies or more in 95% of cases, so 6 or less is a cut-short search


def wilson(k, n):
    z = 1.96
    p, den = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / den, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return 100 * (c - h), 100 * (c + h)


def pct(xs, q):
    xs = sorted(xs)
    return xs[int(q * (len(xs) - 1))]


moves = [(r, k, s) for r in rows for k, s in enumerate(r["steps"])]
six = [x for x in moves if x[2]["pieces"] >= 6]
low = [x for x in moves if x[2]["pieces"] < 6]
first = [x for x in six if x[1] == 0]
later = [x for x in six if x[1] > 0]
print(f"{len(rows)} positions: {dict(collections.Counter(r['outcome'] for r in rows))}")
print(f"{len(moves)} moves by the computer, {len(six)} with 6 pieces on the board, {len(low)} with 5 or fewer")
slower = lambda s: s["after"].startswith("loss") and int(s["after"].split()[1]) > s["d"] - 1
print(f"with 5 or fewer pieces (its own table): gave the win away {sum(threw(s) for r, k, s in low)}, "
      f"made it slower {sum(slower(s) for r, k, s in low)}, longest move {max(s['seconds'] for r, k, s in low):.2f} s")

print("\nmoves with 6 pieces where its search saw no forced result")
for label, xs in (("first move of a play-out (engine just started)", first), ("later moves (engine running)", later)):
    xs = [x for x in xs if x[2]["verdict"] == "open"]
    dep, secs = [s["depth"] for r, k, s in xs], [s["seconds"] for r, k, s in xs]
    t = sum(threw(s) for r, k, s in xs)
    print(f"  {label:<48} {len(xs):>5}  depth mean {st.mean(dep):.1f}, 5th percentile {pct(dep, .05)}, median {st.median(dep):.0f}"
          f"  seconds mean {st.mean(secs):.2f}, over 1.6 s {sum(x > 1.6 for x in secs)}  gave the win away {t} = {100 * t / len(xs):.2f}%")
print("  the first moves, by the depth reached")
for a, b in ((1, SHALLOW), (SHALLOW + 1, 10), (11, 14), (15, 99)):
    xs = [s for r, k, s in first if s["verdict"] == "open" and a <= s["depth"] <= b]
    if xs:
        t = sum(threw(s) for s in xs)
        print(f"    depth {a:>2} to {b:>2}  {len(xs):>4}  mean {st.mean(s['seconds'] for s in xs):.2f} s  gave the win away {t} = {100 * t / len(xs):.1f}%")
cut = {r["id"] for r, k, s in first if s["verdict"] == "open" and s["depth"] <= SHALLOW}
thrown = [x for x in six if threw(x[2])]
print(f"\nplay-outs whose first move was cut short (open result, depth {SHALLOW} or less): {len(cut)} of {len(rows)}")
print(f"moves that gave a win away: {len(thrown)}, all with 6 pieces on the board: {all(s['pieces'] >= 6 for r, k, s in thrown)}, "
      f"its own verdict {dict(collections.Counter(s['verdict'] for r, k, s in thrown))}")
a = [s["d"] for r, k, s in thrown if k == 0 and s["depth"] <= SHALLOW]
b = [s["d"] for r, k, s in thrown if k == 0 and s["depth"] > SHALLOW]
c = [s["d"] for r, k, s in thrown if k > 0]
print(f"  on a first move that was cut short: {len(a)}, the win was {sorted(a)} plies off")
print(f"  on a first move searched deeper:    {len(b)}, nearest {min(b)} plies off")
print(f"  on a later move:                    {len(c)}, nearest {min(c)} plies off")

print("\nlater moves only, by how far the win was when it moved")
print("  distance    moves   gave the win away   its search had proved the win")
for lo, hi in ((1, 1), (3, 5), (7, 11), (13, 19), (21, 29), (31, 45), (47, 69), (71, 999)):
    xs = [s for r, k, s in later if lo <= s["d"] <= hi]
    t = sum(threw(s) for s in xs)
    name = f"{lo}" if lo == hi else f"{lo}+" if hi == 999 else f"{lo}-{hi}"
    print(f"  {name:<9} {len(xs):>6}   {t:>3} = {100 * t / len(xs):5.2f}%        {100 * sum(s['verdict'] == 'win' for s in xs) / len(xs):5.1f}%")
t = sum(threw(s) for r, k, s in later)
near = [s for r, k, s in later if s["d"] <= 29]
print(f"  all       {len(later):>6}   {t:>3} = {100 * t / len(later):5.2f}%")
print(f"  29 plies or nearer: {sum(threw(s) for s in near)} of {len(near)} (95% range of the rate: 0 to {wilson(0, len(near))[1]:.2f}%)")

print(f"\npositions by how far the win was at the start: all, and without the {len(cut)} whose first move was cut short")
for name, lo, hi in (("3-5", 3, 5), ("7-11", 7, 11), ("13-19", 13, 19), ("21-29", 21, 29), ("31-45", 31, 45), ("47-69", 47, 69), ("71+", 71, 999)):
    xs = [r for r in rows if lo <= r["d0"] <= hi]
    ys = [r for r in xs if r["id"] not in cut]
    k, n = sum(map(won, ys)), len(ys)
    rule = sum(r["outcome"] == "no_progress" for r in ys)
    print(f"  {name:<6} all {sum(map(won, xs)):>3} of {len(xs):>3} = {100 * sum(map(won, xs)) / len(xs):5.1f}%   without {k:>3} of {n:>3} = {100 * k / n:5.1f}% "
          f"(95% range {wilson(k, n)[0]:.1f} to {wilson(k, n)[1]:.1f})" + (f"   {rule} of the rest stopped by the 30-move rule" if rule else ""))

print("\nthe play-outs the 30-move rule stopped")
for r in rows:
    if r["outcome"] == "no_progress":
        ds = [s["d"] for s in r["steps"]]
        jump = max(range(1, len(ds)), key=lambda i: ds[i] - ds[i - 1])
        tail = r["steps"][jump:]
        print(f"  id {r['id']}: win in {r['d0']} at the start; at move {jump} the win was {ds[jump - 1]} plies off and its move made it {ds[jump]}; "
              f"then {len(tail)} moves, each 2 plies nearer: {all(x['d'] - y['d'] == 2 for x, y in zip(tail, tail[1:]))}; stopped {ds[-1]} plies from the win; "
              f"pieces then {tail[-1]['pieces']}")

print("\npositions that games reached, by deal")
for deal in sorted({r["deal"] for r in rows}):
    g = [r for r in rows if r["deal"] == deal and r["source"] == "game"]
    bad = [(r["id"], r["outcome"], f"win in {r['d0']}", "first move cut short" if r["id"] in cut else "") for r in g if not won(r)]
    print(f"  {deal:<34} {sum(map(won, g)):>3} of {len(g):>3}  {bad if bad else ''}")

sl = [(r, k, s) for r, k, s in six if slower(s)]
extra = [int(s["after"].split()[1]) - (s["d"] - 1) for r, k, s in sl]
print(f"\nmoves with 6 pieces that kept the win but made it slower: {len(sl)} of {len(six)}, by its own verdict "
      f"{dict(collections.Counter(s['verdict'] for r, k, s in sl))}; {st.mean(extra):.1f} plies slower on average, {max(extra)} at most")
conv = [r for r in rows if won(r)]
ex = [r["plies"] - r["d0"] for r in conv]
print(f"won positions: {len(conv)}, {sum(e == 0 for e in ex)} in the table's own number of plies, {st.mean(ex):.2f} plies more on average, {max(ex)} at most")
print("\nopen moves with 6 pieces on a running engine, by deal")
for deal in sorted({r["deal"] for r in rows}):
    xs = [s for r, k, s in later if r["deal"] == deal and s["verdict"] == "open"]
    print(f"  {deal:<34} {len(xs):>4}  mean depth {st.mean(s['depth'] for s in xs):.1f}  mean {st.mean(s['seconds'] for s in xs):.2f} s")

if against:
    other = {r["id"]: r for f in sorted(glob.glob(f"{against}/results-*.jsonl")) for r in map(json.loads, open(f))}
    both = [(other[r["id"]], r) for r in rows if r["id"] in other]
    same = all(a["start"] == b["start"] for a, b in both)
    print(f"\nagainst {against}: {len(both)} positions in both runs, the same positions: {same}")
    ocut = {a["id"] for a, b in both if a["steps"][0]["verdict"] == "open" and a["steps"][0]["depth"] <= SHALLOW}
    print(f"  first move cut short (open result, depth {SHALLOW} or less): there {len(ocut)}, here {len(cut)}")
    w = lambda r: won(r)
    for label, pairs in (("all positions", both), ("positions whose first move was cut short there", [(a, b) for a, b in both if a["id"] in ocut]),
                         ("the other positions", [(a, b) for a, b in both if a["id"] not in ocut])):
        n = len(pairs)
        bb, ab, ba, nn = (sum(w(a) and w(b) for a, b in pairs), sum(w(a) and not w(b) for a, b in pairs),
                          sum(not w(a) and w(b) for a, b in pairs), sum(not w(a) and not w(b) for a, b in pairs))
        # Sign test on the positions that changed: the chance of a split at least this uneven if nothing changed.
        k, m = min(ab, ba), ab + ba
        chance = min(1.0, 2 * sum(math.comb(m, i) for i in range(k + 1)) / 2 ** m) if m else 1.0
        print(f"  {label:<48} {n:>4}: won in both {bb}, only there {ab}, only here {ba}, in neither {nn}"
              f"   (chance of that split if nothing changed: {chance:.3f})")
    print("  won there and here, by how far the win was at the start")
    for name, lo, hi in (("3-5", 3, 5), ("7-11", 7, 11), ("13-19", 13, 19), ("21-29", 21, 29), ("31-45", 31, 45), ("47-69", 47, 69), ("71+", 71, 999)):
        ps = [(a, b) for a, b in both if lo <= b["d0"] <= hi]
        if ps:
            print(f"    {name:<6} there {sum(w(a) for a, b in ps):>3} of {len(ps):>3} = {100 * sum(w(a) for a, b in ps) / len(ps):5.1f}%"
                  f"   here {sum(w(b) for a, b in ps):>3} of {len(ps):>3} = {100 * sum(w(b) for a, b in ps) / len(ps):5.1f}%")
