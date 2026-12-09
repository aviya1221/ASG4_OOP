"""S14h: commanded speed by wheel band (straight / mid / lock) from replay.csv files.
usage: python races/s14h/speed_split.py <replay_dir> [...]"""
import csv, sys
import numpy as np
for d in sys.argv[1:]:
    rows = [r for r in csv.DictReader(open(f"{d}/replay.csv")) if r["mode"] in ("pass", "track") and r["tier"] == "0"]
    w = np.array([abs(float(r["wheel"]) - 50) for r in rows]); v = np.array([float(r["speed"]) for r in rows])
    out = []
    for name, lo, hi in (("straight |w|<10", 0, 10), ("mid 10-35", 10, 35), ("lock >=35", 35, 99)):
        m = (w >= lo) & (w < hi)
        out.append(f"{name}: n {m.sum():4d} v med {np.median(v[m]):5.1f} p90 {np.percentile(v[m], 90):5.1f}" if m.any() else name)
    print(d, "\n  " + "\n  ".join(out))
