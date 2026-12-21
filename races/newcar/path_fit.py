"""S14y12: straights from the phone track (phone_circles.py npz): heading, curvature, speed. A circle through each drive.
python races/newcar/path_fit.py track.jpg.npz t0-t1 [...]   (board coordinates: y down along the metre, car drives to y = 0)"""
import sys, numpy as np
d = np.load(sys.argv[1]); T, P = d["t"], d["p"]
for a in sys.argv[2:]:
    lo, hi = map(float, a.split("-")); m = (T >= lo) & (T <= hi) & np.isfinite(P[:, 0]); t, p = T[m], P[m]
    rng, best = np.random.default_rng(0), None
    for _ in range(6000):                                     # RANSAC in time: x(t), y(t) quadratics through 3 frames
        i = np.sort(rng.choice(len(t), 3, replace=False))
        if t[i[2]] - t[i[0]] < 1.2 or min(np.diff(t[i])) < .3: continue
        c = np.polyfit(t[i] - lo, p[i], 2); e = np.hypot(*(p - np.stack([np.polyval(c[:, k], t - lo) for k in (0, 1)], 1)).T)
        if best is None or (e < .9).sum() > best.sum(): best = e < .9
    t, p = t[best], p[best]; L = p[:, 1].max() - p[:, 1]        # way along the board
    c, cov = np.polyfit(L, p[:, 0], 2, cov=True); k, sk = 2 * c[0], 2 * cov[0, 0] ** .5
    th = lambda s: np.degrees(np.arctan(2 * c[0] * s + c[1]))
    v = np.polyfit(t, L, 1)[0]; h = np.degrees(k) * v
    print(f"{a}: {best.sum()}/{m.sum()} frames, way {L.max():.0f} cm, start heading {th(0):+.1f} deg, end {th(L.max()):+.1f}, curvature {k*100:+.3f} +- {sk*100:.3f} /m, "
          f"R {1/k:.0f} cm, v {v:.1f} cm/s, yaw {h:+.1f} deg/s")
