"""S14o2 replay cases: python races/s14o2/cases.py <name> [<name> ...]  (reads races/s14o2/<name>_<run>/replay.csv)

233935 exit 1 (f1104-1150) and exit 2 (f1580-1632): per frame mode letter + hold side (L / R) and the first frame
the hold goes right. 225805 S14v / S14t windows (503-525, 1479-1526): frames with wheel > 50 or a right hold (the
S14t false far-leg reads must not come back).
"""
import csv
import sys
from pathlib import Path

D = Path(__file__).parent


def load(name, run):
    p = D / f"{name}_{run}" / "replay.csv"
    return {int(r["frame"]): r for r in csv.DictReader(open(p))} if p.exists() else None


def strip(rows, lo, hi):
    s, first_r = "", None
    for f in range(lo, hi + 1):
        r = rows.get(f)
        if r is None:
            continue
        m = r["mode"]
        if m == "hold":
            side = "R" if float(r["turn"]) > 0 else "L"
            s += side
            if side == "R" and first_r is None:
                first_r = f
        else:
            s += {"pass": ".", "grace": "g", "stop": "S", "track": "t"}.get(m, "?")
    return s, first_r


for name in sys.argv[1:]:
    print(f"== {name}")
    a = load(name, "20261208_233935")
    if a:
        for lo, hi in ((1104, 1150), (1580, 1632)):
            s, fr = strip(a, lo, hi)
            print(f"  233935 f{lo}-{hi}: {s}  first right hold f{fr}")
    b = load(name, "20261207_225805")
    if b:
        for lo, hi in ((503, 525), (1479, 1526)):
            bad = [f for f in range(lo, hi + 1) if f in b and (float(b[f]["wheel"]) > 50
                   or (b[f]["mode"] == "hold" and float(b[f]["turn"]) > 0))]
            print(f"  225805 f{lo}-{hi}: right frames {bad}")
