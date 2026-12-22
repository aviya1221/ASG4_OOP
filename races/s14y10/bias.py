"""S14y10 block of 2026-12-14 evening: does the car pull to one side? Path curvature (phone) against the sent wheel value.
curvature = gain * (wheel - w0): w0 = the wheel value that really drives straight (50 = no pull). Also the live wheel on straights.
PYTHONPATH=. python races/s14y10/bias.py"""
import csv
import numpy as np
from app.sim import track_gen
B, N = "races/s14y6/20261214_", "races/s14y10/block_2019/c"
RUN = [("own  13:46 s14y9", "134620", "races/s14y9/block_1214/b1.npz"), ("own  13:51 s14y7", "135125", "races/s14y9/block_1214/b2.npz"), ("own  13:54 s14y9", "135457", "races/s14y9/block_1214/b3.npz"),
       ("own  20:19 s14y10", "201912", N + "1.npz"), ("own  20:32 hold19", "203248", N + "2.npz"), ("own  20:37 s14y10", "203743", N + "3.npz"), ("FRND 20:54 s14y10", "205429", N + "4.npz")]
trk = track_gen.get_track("x_pink")
for name, d, f in RUN:
    try: z = np.load(f)
    except OSError: print(name, "no path"); continue
    q = list(csv.DictReader(open(f"{B}{d}/lap/telemetry.csv"))); t, w, s = (np.array([float(r[k] or 0) for r in q]) for k in ("time", "wheel", "speed"))
    g, X = z["t"], z["X"]; k = 3; dx = np.full(X.shape, np.nan); dx[k:-k] = X[2 * k:] - X[:-2 * k]; h = np.arctan2(dx[:, 1], dx[:, 0]); step = np.hypot(*dx.T)
    dh = np.full(len(g), np.nan); dh[k:-k] = (h[2 * k:] - h[:-2 * k] + np.pi) % (2 * np.pi) - np.pi; v = step / (2 * k * .1); cur = -dh / np.maximum(step, 1e-3)     # + = right
    best = None
    for off in np.arange(-6, 16, .1):
        W = np.interp(g - off - .15, t, np.convolve(w, np.ones(13) / 13, "same"), left=np.nan, right=np.nan); m = np.isfinite(W) & np.isfinite(cur) & (v > .06) & (v < .5) & (np.abs(cur) < 12)
        if m.sum() > 120:
            c = np.corrcoef(W[m], cur[m])[0, 1]
            if best is None or c > best[0]: best = (c, off, W, m)
    c, off, W, m = best; mm = m & (W > 15) & (W < 85); p = np.polyfit(W[mm], cur[mm], 1); w0 = -p[1] / p[0]
    bs = []
    rng = np.random.default_rng(0); ix = np.nonzero(mm)[0]
    for _ in range(300):
        st = rng.choice(ix, len(ix) // 10); j = np.concatenate([np.arange(a, a + 10) for a in st]); j = j[(j < len(mm))]; j = j[mm[j]]; a = np.polyfit(W[j], cur[j], 1); bs.append(-a[1] / a[0])
    near = m & (np.abs(W - 50) < 8)
    # straights of the track: |kappa| small over -4..+12 cm
    S = np.array([trk.project(x)[1] if np.isfinite(x[0]) else np.nan for x in X]); str_ = np.zeros(len(g), bool)
    for i in np.nonzero(np.isfinite(S))[0]:
        a = [abs(trk.kappa[int(np.argmin(np.abs(trk.s - u % trk.length)))]) for u in S[i] + np.arange(-.06, .14, .02)]; str_[i] = max(a) < 1.5 and abs(trk.project(X[i])[2]) < .03
    q1 = str_ & m & (np.abs(cur) < 2)
    print(f"{name:18} sync {off:+.1f} s r {c:.2f} | straight at wheel {w0:5.1f} (90 % {np.percentile(bs, 5):.1f}..{np.percentile(bs, 95):.1f}) | wheel within 8 of 50: curvature {np.median(cur[near]):+.2f} /m (n {near.sum()})"
          f" | on straights: wheel median {np.median(W[q1]):.0f} (n {q1.sum()}) | speed cm/s median {100 * np.nanmedian(v[np.isfinite(W) & (v < .5)]):.1f}, on straights {100 * np.median(v[q1]):.1f} at command {np.median(np.interp(g[q1] - off, t, s)):.0f}")
