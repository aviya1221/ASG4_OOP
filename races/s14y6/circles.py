"""S14y6 circles: yaw rate at full lock per lap phase (does the car slow at the same heading every lap?).
python races/s14y6/circles.py races/s14y6/<time>"""
import csv, sys, cv2, numpy as np
sys.path.insert(0, ".")
from app.training import yaw as Y
for s in ("left", "right"):
    t = np.array([float(r["time"]) for r in csv.DictReader(open(f"{sys.argv[1]}/{s}/telemetry.csv"))])
    c, G = cv2.VideoCapture(f"{sys.argv[1]}/{s}/original.mp4"), []
    while (r := c.read())[0]:
        G.append(Y.gray_small(r[1]))
    t = t[:len(G)]
    ix = np.where((t >= 1.5) & (t < 20.4))[0]
    per = Y.lap_period(G, t, ix)[0] * np.mean(np.diff(t[ix])) / np.median(np.diff(t[ix]))   # its lag is in median gaps
    vx = Y.shift_rates(G, t)[ix]
    w = np.abs(vx) * (360 / per) / np.abs(np.median(vx))          # rough scale only; rescaled to 360 deg per lap below
    dt = np.diff(t[ix], prepend=t[ix[0]] - 0.04)
    w *= 360 * (t[ix[-1]] - t[ix[0]]) / per / np.sum(w * dt)
    h = np.cumsum(w * dt)
    print(f"{s}: lap {per:.2f} s = {360 / per:.0f} deg/s mean")
    for lap in range(int(h[-1] // 360) + 1):
        m = [np.median(w[(h >= 360 * lap + a) & (h < 360 * lap + a + 45)]) if ((h >= 360 * lap + a) & (h < 360 * lap + a + 45)).sum() > 5 else np.nan for a in range(0, 360, 45)]
        print("  lap", lap + 1, "yaw per 45 deg of heading", np.round(m))
