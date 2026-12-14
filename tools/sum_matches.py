"""Add up several tools/match_eval.py logs that played one match in parallel (different seeds).

    python3 tools/sum_matches.py LOG [LOG ...]
"""
import math
import re
import sys

w = d = l = skipped = openings = 0
ta = tb = 0.0
for path in sys.argv[1:]:
    text = open(path).read()
    m = re.search(r"A: (\d+) wins, (\d+) draws, (\d+) losses", text)
    t = re.search(r"A ([\d.]+)s, B ([\d.]+)s", text)
    o = re.search(r"(\d+) openings \((\d+) skipped", text)
    if not (m and t and o):
        sys.exit(f"{path} has not finished")
    w, d, l = w + int(m[1]), d + int(m[2]), l + int(m[3])
    ta, tb = ta + float(t[1]), tb + float(t[2])
    openings += int(o[1])
n = w + d + l
score = w + d / 2
z = (score - n / 2) / math.sqrt(n / 4)
print(f"{openings} openings, {n} games: {w} wins, {d} draws, {l} losses = {100 * score / n:.1f}%  "
      f"(chance of this if equal, one-sided: {0.5 * math.erfc(z / math.sqrt(2)):.4f}); thinking time A/B = {ta / tb:.2f}")
