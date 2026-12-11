"""S14x replay scoring: _s14k2 vs _s14x (jumps, short holds, grace, the three card windows)."""
import csv, sys
from pathlib import Path
D = Path(__file__).parent

def load(n):
    return list(csv.DictReader(open(D / n / "replay.csv")))

def episodes(rows, mode):
    out, run = [], 0
    for r in rows:
        if r["mode"] == mode: run += 1
        elif run: out.append(run); run = 0
    if run: out.append(run)
    return out

def stats(rows):
    w = [float(r["wheel"]) for r in rows]
    jumps = sum(abs(b - a) > 30 for a, b in zip(w, w[1:]))
    h = episodes(rows, "hold")
    return dict(jumps=jumps, holds=len(h), short=sum(x <= 3 for x in h), hold_fr=sum(h),
                grace=sum(r["mode"] == "grace" for r in rows), tier0=sum(r["tier"] == "0" for r in rows))

for rec in ("225643", "225805", "152920", "164301"):
    for c in ("s14k2", "s14x"):
        print(rec, c, stats(load(f"{c}_{rec}")))

def window(rec, lo, hi, by="frame"):
    a, b = load(f"s14k2_{rec}"), load(f"s14x_{rec}")
    print(f"--- {rec} {by} {lo}-{hi}: frame time | k2 mode wheel e_far | x mode wheel e_far")
    for ra, rb in zip(a, b):
        v = float(ra[by])
        if lo <= v <= hi:
            print(f"{ra['frame']:>5} {float(ra['time']):6.2f} | {ra['mode']:5} {float(ra['wheel']):5.1f} {float(ra['e_far']):+.2f} "
                  f"| {rb['mode']:5} {float(rb['wheel']):5.1f} {float(rb['e_far']):+.2f}")
if len(sys.argv) > 1:
    for spec in sys.argv[1:]:
        rec, by, lo, hi = spec.split(":")
        window(rec, float(lo), float(hi), by)
