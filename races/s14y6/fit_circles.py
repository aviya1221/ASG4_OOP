"""S14y6: circle fits on phone_circles.py's track. python races/s14y6/fit_circles.py track.jpg.npz t0-t1 [...]"""
import sys, numpy as np
d = np.load(sys.argv[1]); T, P = d["t"], d["p"]
def fit(p):
    A = np.c_[2 * p, np.ones(len(p))]; x = np.linalg.lstsq(A, (p ** 2).sum(1), rcond=None)[0]
    return x[:2], np.sqrt(x[2] + x[0] ** 2 + x[1] ** 2)
for a in sys.argv[2:]:
    a, b = map(float, a.split("-")); m = (T >= a) & (T <= b) & np.isfinite(P[:, 0]); p, t = P[m], T[m]
    rng, best, n0 = np.random.default_rng(0), None, len(p)      # RANSAC: board-edge noise sits far off the circle
    for _ in range(2000):
        q3 = p[rng.choice(len(p), 3, replace=False)]
        try: c, R = fit(q3)
        except np.linalg.LinAlgError: continue
        if not 5 < R < 35: continue
        ok = abs(np.hypot(*(p - c).T) - R) < 1.0
        if best is None or ok.sum() > best.sum(): best = ok
    p, t = p[best], t[best]; c, R = fit(p); print(f"inliers {len(p)} / {n0}")
    ph = np.unwrap(np.arctan2(*(p - c).T[::-1])); w = np.degrees(abs(ph[-1] - ph[0])) / (t[-1] - t[0])
    print(f"{a}-{b}: R {R:.1f} cm, centre {c.round(1)}, resid sd {np.std(np.hypot(*(p - c).T) - R):.2f} cm, yaw {w:.1f} deg/s, v {np.radians(w) * R:.1f} cm/s, laps {abs(ph[-1]-ph[0])/6.283:.2f}")
    q = [];
    for k in range(0, int(abs(ph[-1] - ph[0]) / (2 * np.pi)) + 1):
        s = (abs(ph - ph[0]) >= 2 * np.pi * k) & (abs(ph - ph[0]) < 2 * np.pi * (k + 1))
        if np.ptp(ph[s]) > 4: cc, rr = fit(p[s]); q.append(f"lap {k+1}: R {rr:.1f} centre {cc.round(1)} {np.ptp(t[s]):.1f} s")
    print("   ", "; ".join(q))
    deg = np.degrees(np.arctan2(*(p - c).T[::-1])) % 360; sp = abs(np.gradient(ph, t)) * R
    print("    speed cm/s per 45 deg of position (0 = right edge, 90 = bottom)", [round(float(np.median(sp[(deg >= x) & (deg < x + 45)])), 1) for x in range(0, 360, 45)])
