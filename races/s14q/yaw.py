"""Yaw rate from the car video (background shift, phase correlation on the top band), per window.
python yaw.py RACE t0-t1[,t0-t1...]"""
import sys, cv2, csv, numpy as np
rec = sys.argv[1]; wins = [tuple(map(float, w.split("-"))) for w in sys.argv[2].split(",")]
D = list(csv.DictReader(open(rec + "/debug.csv"))); T = list(csv.DictReader(open(rec + "/telemetry.csv")))
tt = np.array([float(d["time"]) for d in D]); fr = {int(d["frame"]): k for k, d in enumerate(D)}
cap = cv2.VideoCapture(rec + "/original.mp4"); W = cap.get(3); fx = 572.0 * W / 1280.0
prev = None; i = -1; res = {w: [] for w in wins}
while True:
    ok, f = cap.read()
    if not ok: break
    i += 1
    k = fr.get(i)
    g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)[: int(f.shape[0] * 0.45)].astype(np.float32)
    if prev is not None and k is not None:
        t = tt[k]; dt = t - prev[1]
        for w in wins:
            if w[0] <= t <= w[1] and dt > 0:
                (dx, dy), r = cv2.phaseCorrelate(prev[0], g)
                res[w].append((np.degrees(np.arctan(dx / fx)) / dt, float(T[k]["wheel"]), float(T[k]["speed"]), r))
    if k is not None: prev = (g, tt[k])
for w, a in res.items():
    a = np.array(a); m = a[:, 3] > 0.1
    print(f"{w}: yaw median {np.median(a[m,0]):+.0f} deg/s (p25 {np.percentile(a[m,0],25):+.0f} p75 {np.percentile(a[m,0],75):+.0f}), W median {np.median(a[:,1]):.0f}, S median {np.median(a[:,2]):.0f}, n {m.sum()}")
