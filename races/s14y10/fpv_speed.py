"""S14y10: forward speed from the car's own camera (median flow of ground corners, put on the ground with the camera model), calibrated
on the drives that have a phone path. Near-straight wheel only. PYTHONPATH=. python races/s14y10/fpv_speed.py"""
import csv
from concurrent.futures import ProcessPoolExecutor
import cv2, numpy as np
B, N = "races/s14y6/20261214_", "races/s14y10/block_2019/c"; VP = 179.3
R = [("13:46", B + "134620/lap", "races/s14y9/block_1214/b1.npz", 12.7), ("13:54", B + "135457/lap", "races/s14y9/block_1214/b3.npz", 1.1), ("20:19", B + "201912/lap", N + "1.npz", 1.6), ("20:32", B + "203248/lap", N + "2.npz", 1.1),
     ("20:37", B + "203743/lap", N + "3.npz", -.4), ("2nd car 20:54", B + "205429/lap", N + "4.npz", 1.2), ("21:07", B + "210729/lap", None, 0), ("21:34 charged", "races/web_manual_20261214_213444", None, 0)]


def run(a):
    n, d, f, off = a; T = list(csv.DictReader(open(d + "/telemetry.csv"))); t, w, s = (np.array([float(r[k] or 0) for r in T]) for k in ("time", "wheel", "speed"))
    c = cv2.VideoCapture(d + "/original.mp4"); p = None; V = np.full(len(t), np.nan)
    for i in range(len(t)):
        ok, im = c.read()
        if not ok: break
        g = cv2.cvtColor(cv2.resize(im, (640, 360)), cv2.COLOR_BGR2GRAY)
        if p is not None and 0 < t[i] - t[i - 1] < .12:
            m = np.zeros_like(p); m[225:345] = 255; q = cv2.goodFeaturesToTrack(p, 120, .01, 6, mask=m)
            if q is not None and len(q) > 7:
                r, st, _ = cv2.calcOpticalFlowPyrLK(p, g, q, None, winSize=(21, 21), maxLevel=3); b, sb, _ = cv2.calcOpticalFlowPyrLK(g, p, r, None, winSize=(21, 21), maxLevel=3)
                k = (st[:, 0] == 1) & (sb[:, 0] == 1) & (np.abs(b - q).max(axis=(1, 2)) < .7) & (r[:, 0, 1] > VP + 20)
                if k.sum() > 5: V[i] = np.median(1 / (q[k, 0, 1] - VP) - 1 / (r[k, 0, 1] - VP)) / (t[i] - t[i - 1])
        p = g
    sm = np.array([np.nanmedian(V[max(0, i - 6):i + 7]) if np.isfinite(V[max(0, i - 6):i + 7]).sum() > 5 else np.nan for i in range(len(t))])
    st = np.array([w[max(0, i - 8):i + 7].min() > 25 and w[max(0, i - 8):i + 7].max() < 75 and s[max(0, i - 10):i + 1].min() > 10 for i in range(len(t))])
    ph = None
    if f: z = np.load(f); ph = np.interp(t, (z["t"] - off)[np.isfinite(z["v"])], 100 * z["v"][np.isfinite(z["v"])])
    cm = np.array([s[max(0, i - 10):i + 1].mean() for i in range(len(t))]); return n, sm, st, cm, ph


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex: O = list(ex.map(run, R))
    x = np.concatenate([o[1][o[2] & np.isfinite(o[1])] for o in O if o[4] is not None]); y = np.concatenate([o[4][o[2] & np.isfinite(o[1])] for o in O if o[4] is not None])
    k = np.median(y[(y > 8) & (x > 0)] / x[(y > 8) & (x > 0)]); print(f"camera vs phone: r {np.corrcoef(x, y)[0, 1]:.2f}, scale {k:.0f}, median error {np.median(np.abs(k * x - y)):.1f} cm/s (n {len(x)})")
    for n, v, st, c, ph in O:
        f = lambda a, b: (lambda q: f"{k * np.median(v[q]):5.1f}" + (f" [{np.median(ph[q]):4.1f}]" if ph is not None else "       ") + f" n{q.sum():4}" if q.sum() > 12 else "      -          ")(st & np.isfinite(v) & (c >= a) & (c < b))
        print(f"{n:14} near straight, cm/s camera [phone]: 18-20 % {f(18, 20)} | 20-22 % {f(20, 22)} | 22-25 % {f(22, 25)} | 25-31 % {f(25, 31)}")
