"""S14y8: where the edge tracker loses the lane in the two right U-turns, real drives of 2026-12-13 (s14y7).
PYTHONPATH=. python races/s14y8/uturn_modes.py DIR     (DIR: p1_sync.npz, p2_sync.npz of sync_path.py)
One line per pass through s 0.9-2.8 m: every tracker mode with its s range, duration, phone speed, offset (+ = right)."""
import csv, sys
import numpy as np
from app.sim import track_gen as T

tr = T.get_track("x_pink")
for f, d in (("p1", "131753"), ("p2", "131926")):
    z = np.load(f"{sys.argv[1]}/{f}_sync.npz")
    t, X, v = z["t"], z["X"], z["v"]
    ok = np.isfinite(X[:, 0])
    pr = [tr.project(p) if o else (0, np.nan, np.nan) for p, o in zip(X, ok)]
    s, lat = np.array([p[1] for p in pr]), np.array([p[2] for p in pr])
    R = list(csv.DictReader(open(f"races/web_manual_20261213_{d}/debug.csv")))
    ft = np.array([float(r["time"]) for r in R]); m = [r["et_mode"] for r in R]
    print("==", d, "phone covers", round(t[ok][0], 1), round(t[ok][-1], 1))
    i = 0
    while i < len(m):
        j = i
        while j + 1 < len(m) and m[j + 1] == m[i]:
            j += 1
        a, b = ft[i], ft[j]
        q = lambda x, y: y[np.argmin(np.where(ok, abs(t - x), 9e9))]
        if m[i] in ("hold", "stop", "grace") and b - a > 0.15:
            k = ok & (t >= a) & (t <= b)
            print(f"{m[i]:5} t {a:5.1f}-{b:5.1f} ({b-a:4.2f} s)  s {q(a, s):.2f}-{q(b, s):.2f}  lat {100*q(a, lat):+.1f} -> {100*q(b, lat):+.1f} cm"
                  f"  v {100*q(a, v):.0f} -> {100*q(b, v):.0f}  turn {R[i]['et_turn']} {T.spot_name('x_pink', q(a, s))}")
        i = j + 1
