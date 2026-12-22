"""S14y10 block, 2026-12-14 evening: real speed by command, and every U pass (offset, modes, wrong-side wheel), from the live logs + phone paths.
PYTHONPATH=. python races/s14y10/evening.py"""
import csv
import numpy as np
from app.sim import track_gen
B, N = "races/s14y6/20261214_", "races/s14y10/block_2019/c"; P = "races/s14y9/block_1214/b"
RUN = [("own 13:46", "134620", P + "1.npz", 12.7), ("own 13:51", "135125", P + "2.npz", .8), ("own 13:54", "135457", P + "3.npz", 1.1),
       ("own 20:19 y10", "201912", N + "1.npz", 1.6), ("own 20:32 h19", "203248", N + "2.npz", 1.1), ("own 20:37 y10", "203743", N + "3.npz", -.4), ("FRIEND 20:54", "205429", N + "4.npz", 1.2)]
trk = track_gen.get_track("x_pink"); BIN = ((15, 17), (17, 19), (18.9, 20), (20, 22), (22, 25), (25, 31)); ALL = {}
for name, d, f, off in RUN:
    z = np.load(f); T = list(csv.DictReader(open(f"{B}{d}/lap/telemetry.csv"))); D = list(csv.DictReader(open(f"{B}{d}/lap/debug.csv"))); n = min(len(T), len(D)); T, D = T[:n], D[:n]
    t, w, s = (np.array([float(r[k] or 0) for r in T]) for k in ("time", "wheel", "speed")); md = np.array([r["et_mode"] for r in D])
    g, X = z["t"] - off, z["X"]; pr = [trk.project(x) if np.isfinite(x[0]) else (0, np.nan, np.nan) for x in X]; S, L = np.array([p[1] for p in pr]), 100 * np.array([p[2] for p in pr])
    v = np.where(np.isfinite(z["v"]), z["v"], np.nan) * 100
    c = np.array([s[(t > a - .5) & (t <= a)].mean() if ((t > a - .5) & (t <= a)).sum() > 5 and s[(t > a - .5) & (t <= a)].min() > 10 else np.nan for a in g])
    W = np.array([w[(t > a - .5) & (t <= a)] if ((t > a - .5) & (t <= a)).sum() > 5 else np.array([np.nan]) for a in g], dtype=object)
    st = np.array([x.min() > 25 and x.max() < 75 for x in W]); lk = np.array([x.min() > 95 or x.max() < 5 for x in W]); on = np.abs(L) < 9
    r = lambda q: " ".join(f"{np.median(v[q & (c >= a) & (c < b) & on & np.isfinite(v)]):5.1f}({(q & (c >= a) & (c < b) & on & np.isfinite(v)).sum():3})" if (q & (c >= a) & (c < b) & on & np.isfinite(v)).sum() > 4 else "    -     " for a, b in BIN)
    print(f"{name:14} near straight {r(st)} | full lock {r(lk)}")
    ALL[name] = (g, S, L, v, t, w, s, md)
print("   (cm/s at command", BIN, ")\n")
for name in list(ALL)[3:]:
    g, S, L, v, t, w, s, md = ALL[name]; print("==", name, f"| time on board with speed < 4 cm/s while driven: {100 * np.mean((v < 4)[(np.interp(g, t, s, left=0, right=0) > 10) & np.isfinite(v) & (abs(L) < 9)]):.0f} %", "| stop frames", int((md == "stop").sum()))
    for u, a, b in (("U1", 1.15, 1.65), ("U2", 2.2, 2.75)):
        q = np.nonzero((S > a) & (S < b))[0]
        for h in np.split(q, np.nonzero(np.diff(q) > 15)[0] + 1):
            if len(h) < 6: continue
            t0, t1 = g[h[0]], g[h[-1]]; k = (t >= t0) & (t <= t1)
            if k.sum() < 10: continue
            lf = (w[k] < 20); run = mx = 0
            for x in lf: run = run + 1 if x else 0; mx = max(mx, run)
            print(f"   {u} {t0:5.1f}-{t1:5.1f} s ({t1 - t0:4.1f} s) offset {np.nanmin(L[h]):+5.1f}..{np.nanmax(L[h]):+4.1f} cm (- = left/outside) speed {np.nanmedian(v[h]):4.1f} cmd {s[k][s[k] > 1].mean() if (s[k] > 1).any() else 0:4.1f} | pass {100 * (md[k] == 'pass').mean():3.0f} % hold {100 * (md[k] == 'hold').mean():3.0f} % stop {(md[k] == 'stop').sum():3} | longest left-wheel run {mx} frames")
