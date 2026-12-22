"""S14y14 P1a: the CH1 at which the car drives straight, from the live log. Straights = pass, tier 0, |e_far| < 0.8, >= 1.2 s;
d(lat)/dt (5 frames) against CH1 of the wheel 3 frames earlier (4-frame mean); zero crossing = straight CH1; bootstrap over segments.
python races/newcar/trim_half.py LAP_DIR [...]   (block.json one level up gives the trim)"""
import sys, csv, json, numpy as np
LAG = 3
def ch1(w, tr):  # below knee only (straights)
    d = (w - 50) / 50; return 128 + tr + d * (61 if d > 0 else 64)
for b in sys.argv[1:]:
    D = list(csv.DictReader(open(b + "/debug.csv"))); T = list(csv.DictReader(open(b + "/telemetry.csv")))
    n = min(len(D), len(T)); f = lambda R, k: np.array([float(R[i][k] or 'nan') for i in range(n)])
    t, w = f(T, "time"), f(T, "wheel"); lat, ef = f(D, "lateral_err"), f(D, "e_far")
    ok = np.array([D[i]["et_mode"] == "pass" and D[i]["tier"] == "0" for i in range(n)]) & (abs(ef) < .8)
    tr = json.load(open(b + "/../block.json"))["mapping"]["steer_trim"]
    segs = []; i = 0
    while i < n:
        if not ok[i]: i += 1; continue
        j = i
        while j + 1 < n and ok[j + 1]: j += 1
        if t[j] - t[i] >= 1.2: segs.append((i, j))
        i = j + 1
    rows = []
    for si, (i, j) in enumerate(segs):
        h = (i + j) // 2
        for q in range(i + 3 + LAG, j - 2):
            dl = (lat[q + 2] - lat[q - 2]) / (t[q + 2] - t[q - 2]); a = np.nanmean(w[q - LAG - 3:q - LAG + 1])
            rows.append((si, int(q >= h), a, dl, ch1(a, tr)))
    R = np.array(rows); m = np.isfinite(R).all(1); R = R[m]
    p = np.polyfit(R[:, 4], R[:, 3], 1); z = -p[1] / p[0]
    # bootstrap over segments
    rng = np.random.default_rng(1); bs = []
    for _ in range(2000):
        pick = rng.choice(len(segs), len(segs)); X = np.concatenate([R[R[:, 0] == s] for s in pick])
        if np.ptp(X[:, 4]) < 1: continue
        q = np.polyfit(X[:, 4], X[:, 3], 1)
        if q[0] < 0: bs.append(-q[1] / q[0])
    lo, hi = np.percentile(bs, [10, 90])
    print(f"== {b.split('/')[2]} trim {tr}: straight CH1 {z:.1f} (bootstrap over {len(segs)} segments, 10-90 %: {lo:.1f}..{hi:.1f}) -> trim for straight {z-128:+.1f}; slope {p[0]:+.4f} lat/s per CH1")
    for half in (0, 1):
        X = R[R[:, 1] == half]; zz = np.mean(X[:, 4]) - np.mean(X[:, 3]) / p[0]
        print(f"   half {half+1}: mean CH1 {np.mean(X[:,4]):.1f} mean dlat/dt {np.mean(X[:,3]):+.3f} -> straight CH1 {zz:.1f}")
    print("   per segment straight CH1:", " ".join(f"{np.mean(R[R[:,0]==s][:,4]) - np.mean(R[R[:,0]==s][:,3]) / p[0]:.0f}" for s in range(len(segs))))
