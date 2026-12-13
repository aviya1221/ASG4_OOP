"""S14y8: the car's speed model on the pink board, from the two phone videos of 2026-12-13 (131753 / 131926).
python races/s14y8/fit_speed.py DIR [LOCK16 m/s]   (DIR: p1_sync.npz, p2_sync.npz = time s, path m, speed m/s, wheel, speed % at 10 Hz)
Model = Vehicle: target = curve(speed %) x (1 - loss x |steer share|^2), first-order up (tau), constant coast down."""
import sys
import numpy as np

LOCK16 = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
P = []
for f in ("p1", "p2"):
    z = np.load(f"{sys.argv[1]}/{f}_sync.npz")
    t, v, w, sp, X = (z[k] for k in ("t", "v", "w", "sp", "X"))
    step = np.r_[0, np.hypot(*np.diff(X, axis=0).T)]
    bad = ~np.isfinite(v) | (v > 0.33) | (np.nan_to_num(step, nan=1) > 0.05)
    good = np.array([not bad[max(0, i - 3): i + 4].any() for i in range(len(v))])
    if f == "p2":
        good &= t < 29.5                        # later the car is in the hand / the tracker lost it
    P.append((t, v, w, sp, good))


def sim(th, t, w, sp):
    c16, c20, c28, loss, tau, coast, lag = th
    if LOCK16:                      # tie the steady speed at full lock, 16 %, to the measured circles / U-turns
        loss = 1 - LOCK16 / c16
    tt = np.arange(t[0], t[-1], 0.02)
    W, S = np.interp(tt - lag, t, w), np.interp(tt - lag, t, sp)
    tgt = np.interp(S, [0, 10, 16, 20, 28], [0, 0, c16, c20, c28])
    tgt *= 1 - loss * np.clip((np.abs(W - 50) - 2) / 48, 0, 1) ** 2
    v, out = 0.0, np.zeros(len(tt))
    for i, g in enumerate(tgt):
        v = v + (g - v) * 0.02 / tau if g > v else max(g, v - coast * 0.02)
        out[i] = v
    return np.interp(t, tt, np.convolve(np.pad(out, 10, "edge"), np.ones(21) / 21, "valid"))     # like the 0.4 s speed window


def res(th):
    return np.concatenate([(sim(th, t, w, sp) - v)[g] for t, v, w, sp, g in P]) * 100


cost = lambda th: float(np.sum(4 * 2 * (np.sqrt(1 + (res(th) / 2) ** 2) - 1)))          # soft-L1, 2 cm/s
lo, hi = np.array([max(.05, LOCK16), .1, .12, 0, .05, .05, -.4]), np.array([.25, .3, .4, .9, 1, 2, .5])
rng = np.random.default_rng(0)
pop = sorted(((cost(x), x) for x in rng.uniform(lo, hi, (300, 7))), key=lambda p: p[0])[:30]
for g in range(120):                                            # differential evolution
    for i in range(len(pop)):
        a, b, c = (pop[j][1] for j in rng.choice(len(pop), 3, replace=False))
        x = np.where(rng.random(7) < .8, np.clip(a + .6 * (b - c), lo, hi), pop[i][1])
        k = cost(x)
        if k < pop[i][0]:
            pop[i] = (k, x)
pop.sort(key=lambda p: p[0])
th = pop[0][1]
if LOCK16:
    th[3] = 1 - LOCK16 / th[0]
names = ("v16", "v20", "v28", "lock loss", "tau up s", "coast m/s2", "lag s")
print({k: round(float(x), 3) for k, x in zip(names, th)}, "rms cm/s", round(float(np.sqrt(np.mean(res(th) ** 2))), 1),
      "n", len(res(th)))
for (t, v, w, sp, g) in P:
    m = sim(th, t, w, sp)
    L = g & (np.abs(w - 50) > 45) & (sp > 10) & (sp < 17)
    St = g & (np.abs(w - 50) < 12) & (sp > 15)
    print("full lock at 16 %: real / model cm/s", np.round(100 * np.percentile(v[L], [10, 50, 90]), 1),
          np.round(100 * np.percentile(m[L], [10, 50, 90]), 1), L.sum(), "| near straight", np.round(100 * np.median(v[St]), 1),
          np.round(100 * np.median(m[St]), 1), "speed %", np.median(sp[St]), St.sum())
