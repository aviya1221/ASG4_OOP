"""S14o2 replay counts: python races/s14o2/score.py <name> [<name> ...]  (base = _s14z, first column)

Per run: |d wheel| > 30 jumps, hold episodes / <= 3 frames / hold frames, tier 0, and for each candidate the hold
frames whose side differs from base (start frame, length, base side -> candidate side).
"""
import csv
import sys
from pathlib import Path

D = Path(__file__).parent
RUNS = ["20261208_233935", "20261207_225805", "20261207_225643", "20261208_152920", "20261208_164301",
        "20261208_175621", "20261208_231727"]


def load(name, run):
    p = D / f"{name}_{run}" / "replay.csv"
    return list(csv.DictReader(open(p))) if p.exists() else None


def counts(rows):
    w = [float(r["wheel"]) for r in rows]
    eps, start = [], None
    for i, r in enumerate(rows + [{"mode": ""}]):
        if r["mode"] == "hold" and start is None:
            start = i
        elif r["mode"] != "hold" and start is not None:
            eps.append(i - start)
            start = None
    t0 = sum(r["tier"] == "0" for r in rows)
    return (f"jumps {sum(abs(b - a) > 30 for a, b in zip(w, w[1:])):>3} holds {len(eps):>3} / short "
            f"{sum(n <= 3 for n in eps):>2} / fr {sum(eps):>4} tier0 {t0}")


def side(r):
    return ("R" if float(r["turn"]) > 0 else "L") if r["mode"] == "hold" else ""


def diffs(base, cand):
    b = {r["frame"]: side(r) for r in base}
    out, cur = [], None
    for r in cand:
        sb, sc = b.get(r["frame"], ""), side(r)
        d = sb and sc and sb != sc
        if d and cur is None:
            cur = [r["frame"], 0, sb, sc]
        if d:
            cur[1] += 1
        elif cur is not None:
            out.append(cur)
            cur = None
    if cur:
        out.append(cur)
    return " ".join(f"f{f}x{n}:{a}>{c}" for f, n, a, c in out) or "-"


names = ["base"] + sys.argv[1:]
for run in RUNS:
    base = load("base", run)
    print(f"== {run}")
    for n in names:
        rows = load(n, run)
        if rows is None:
            continue
        extra = "" if n == "base" or base is None else "  side changed: " + diffs(base, rows)
        print(f"  {n:6s} {counts(rows)}{extra}")
