"""S14y10: white board (three fast laps, 164301) against the pink drives of 2026-12-14, from the live logs and the track files.
PYTHONPATH=. python races/s14y10/white_pink.py WHITE_DIR"""
import csv, sys; sys.path.insert(0, "races/s14y10")
import numpy as np
from app.sim import track_gen
from drives import D
for n, d in [("white 164301", sys.argv[1])] + [("pink " + k, D[k]) for k in "123"]:
    T = list(csv.DictReader(open(d + "/telemetry.csv"))); B = list(csv.DictReader(open(d + "/debug.csv"))); k = min(len(T), len(B)); T, B = T[:k], B[:k]
    s = np.array([float(r["speed"] or 0) for r in T]); w = np.array([float(r["wheel"] or 50) for r in T]); m = np.array([r["et_mode"] for r in B]); q = s > 1
    tier = np.array([r["det_tier"] for r in B]); h = q & (m == "hold")
    e = np.diff(np.concatenate([[0], h.astype(int), [0]])); t = np.array([float(r["time"]) for r in B]); a, b = np.nonzero(e == 1)[0], np.nonzero(e == -1)[0] - 1
    L = t[b] - t[a] if len(a) else np.zeros(1)
    pr = [x for x in B if x.get("filt_tier") == "3"]
    print(f"{n:13} command mean {s[q].mean():4.1f} %, at 16-17 %: {100 * (s[q] < 17).mean():3.0f} % of the time (wheel 25-75: {100 * ((s < 17) & (abs(w - 50) < 25))[q].mean():2.0f} %) | detector tier 0 {100 * (tier[q] == '0').mean():3.0f} %"
          f" | filter rejected {100 * len(pr) / k:3.0f} % | hold {100 * h.sum() / q.sum():3.0f} %, longest {L.max():.1f} s, over 1 s: {(L > 1).sum()} in {t[-1]:.0f} s | full lock {100 * ((w[q] < 2) | (w[q] > 98)).mean():3.0f} %")
for n in ("x_home", "x_pink"):
    k = track_gen.get_track(n); r = 100 / np.maximum(np.abs(k.kappa), 1e-6); print(n, f"length {k.length:.2f} m, lane {100 * k.lane_w:.1f} cm, min R {np.percentile(r, 1):.1f} cm, share R < 12 cm {100 * (r < 12).mean():.0f} %", "longest bend with R < 12 cm: %.0f deg" % max(np.degrees(abs(np.sum((k.kappa * k.length / k.n)[g]))) for g in np.split(np.arange(k.n), np.nonzero(np.diff((r < 12).astype(int)))[0] + 1) if r[g[0]] < 12))
