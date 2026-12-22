"""S14y10 evening block: every left-wheel run (>= 5 frames, wheel < 20) inside U2, with the car's offset when it starts.
PYTHONPATH=. python races/s14y10/evening_left.py"""
import csv
import numpy as np
from app.sim import track_gen
B, N = "races/s14y6/20261214_", "races/s14y10/block_2019/c"; trk = track_gen.get_track("x_pink")
for name, d, f, off in (("20:19", "201912", 1, 1.6), ("20:32", "203248", 2, 1.1), ("20:37", "203743", 3, -.4), ("friend", "205429", 4, 1.2)):
    z = np.load(f"{N}{f}.npz"); T = list(csv.DictReader(open(f"{B}{d}/lap/telemetry.csv"))); D = list(csv.DictReader(open(f"{B}{d}/lap/debug.csv"))); n = min(len(T), len(D)); g = z["t"] - off
    p = [trk.project(x) if np.isfinite(x[0]) else (0, np.nan, np.nan) for x in z["X"]]; S, L = np.array([q[1] for q in p]), np.array([q[2] for q in p]) * 100
    t = np.array([float(r["time"]) for r in T[:n]]); w = np.array([float(r["wheel"]) for r in T[:n]]); q = np.nonzero(w < 20)[0]
    for h in np.split(q, np.nonzero(np.diff(q) > 1)[0] + 1):
        if len(h) < 5: continue
        j = int(np.argmin(abs(g - t[h[0]]))); j2 = int(np.argmin(abs(g - t[h[-1]])))
        if not (2.15 < S[j] < 2.72): continue
        print(f"{name} {t[h[0]]:.2f}-{t[h[-1]]:.2f} s={S[j]:.2f}..{S[j2]:.2f} offset {L[j]:+.1f} -> {L[j2]:+.1f} cm, before:", " ".join(f"{D[i]['et_mode'][0]}{float(D[i]['et_turn'] or 0):+.0f}/w{w[i]:.0f}/lat{float(D[i]['lateral_err'] or 0):+.1f}/ef{float(D[i]['e_far'] or 0):+.1f}" for i in range(max(h[0] - 6, 0), h[0] + 3)))
    k = np.interp(g, t, np.array([float(r["speed"]) for r in T[:n]]), left=0, right=0) > 10
    o = np.nonzero(k & (np.abs(L) > 8))[0]; print(name, "driven with |offset| > 8 cm:", [(round(float(g[h[0]]), 1), round(float(g[h[-1]]), 1), "s %.2f" % S[h[0]], "max %.0f" % np.nanmax(abs(L[h]))) for h in np.split(o, np.nonzero(np.diff(o) > 5)[0] + 1) if len(h) > 2])
    up = np.nonzero((S[:-1] < .2) & (S[1:] >= .2) & (S[1:] < .6))[0]; print(name, "crosses s 0.2 at", np.round(g[up], 1), "laps", np.round(np.diff(g[up]), 1))
