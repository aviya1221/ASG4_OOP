"""S14y10: real speed (phone path) and yaw rate against the live speed command (mean of the last 0.5 s), wheel near straight
and at full lock, three drives of 2026-12-14, car on the board. PYTHONPATH=. python races/s14y10/speed.py"""
import csv, sys; sys.path.insert(0, "races/s14y10")
import numpy as np
from drives import D
from score import OFF
R = []
for d in "123":
    q = list(csv.DictReader(open(f"{D[d]}/telemetry.csv"))); z = np.load(f"races/s14y9/block_1214/b{d}.npz")
    t, w, s = (np.array([float(r[k] or 0) for r in q]) for k in ("time", "wheel", "speed")); g = z["t"] - OFF[d]
    X = z["X"]; dx = np.full(X.shape, np.nan); dx[2:-2] = X[4:] - X[:-4]; h = np.arctan2(dx[:, 1], dx[:, 0])
    for i in range(6, len(g) - 6):
        m = (t > g[i] - .5) & (t <= g[i])
        if m.sum() < 6 or s[m].min() < 10 or not np.isfinite(z["v"][i]): continue
        dh = np.degrees((h[i + 4] - h[i - 4] + np.pi) % (2 * np.pi) - np.pi) / .8 if np.isfinite(h[i + 4] + h[i - 4]) else np.nan
        kind = "straight" if 25 < w[m].min() and w[m].max() < 75 else "lock" if (w[m].min() > 95 or w[m].max() < 5) else "-"
        R.append((d, kind, s[m].mean(), 100 * z["v"][i], abs(dh)))
for kind in ("straight", "lock"):
    print(kind, "  median cm/s (share < 5 cm/s) n, drives 1 / 2 / 3" + (", deg/s" if kind == "lock" else ""))
    for a, b in ((15, 16.5), (16.5, 17), (17, 17.5), (17.5, 18), (18, 18.5), (18.5, 19), (19, 20), (20, 22), (22, 25), (25, 29)):
        o = []
        for d in "123":
            v = np.array([r[3:] for r in R if r[0] == d and r[1] == kind and a <= r[2] < b])
            o.append(f"{np.median(v[:, 0]):5.1f} ({100 * (v[:, 0] < 5).mean():3.0f} %) {len(v):3}" + (f" {np.nanmedian(v[:, 1]):4.0f}" if kind == "lock" else "") if len(v) > 4 else "      -         ")
        print(f"  {a:4}-{b:<4}", " | ".join(o))
