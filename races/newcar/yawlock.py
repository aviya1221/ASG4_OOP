"""S14y14 P1a. python races/newcar/yawlock.py LAP_DIR [...]
In-car yaw proxy at lock: horizontal image shift (phase correlation, upper band) per second, frames where the wheel was
< 5 (or > 95) for the previous 0.15 s. Per speed command. Ratio left/right compare between drives (same camera)."""
import sys, csv, numpy as np, cv2
for b in sys.argv[1:]:
    T = list(csv.DictReader(open(b + "/telemetry.csv"))); t = np.array([float(r["time"]) for r in T]); w = np.array([float(r["wheel"]) for r in T]); sp = np.array([float(r["speed"]) for r in T])
    c = cv2.VideoCapture(b + "/original.mp4"); prev = None; out = {"L": {}, "R": {}}; i = 0
    while i < len(t):
        ok, im = c.read()
        if not ok: break
        g = cv2.cvtColor(cv2.resize(im, (320, 180)), cv2.COLOR_BGR2GRAY).astype(np.float32)[40:120]
        if prev is not None and i > 0:
            back = (t >= t[i] - .15) & (t <= t[i])
            side = "L" if np.all(w[back] < 5) else "R" if np.all(w[back] > 95) else None
            if side:
                (dx, dy), resp = cv2.phaseCorrelate(prev, g); dt = t[i] - t[i - 1]
                if resp > .1 and 0 < dt < .2: out[side].setdefault(int(sp[i]), []).append(dx / dt)
        prev = g; i += 1
    print("==", b.split("/")[2])
    for s in out:
        for v, L in sorted(out[s].items()):
            if len(L) >= 8: print(f"  {s} speed {v}: n {len(L)} median shift {np.median(L):+.0f} px/s (IQR {np.percentile(L,25):+.0f}..{np.percentile(L,75):+.0f})")
