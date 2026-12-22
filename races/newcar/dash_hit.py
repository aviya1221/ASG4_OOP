"""S14y10 line_local_rel: is the detected centre on a real centre dash? Per frame, dash blobs are found apart from the detector (darker
than 0.80 x the median of a 91 px window, on pink, small and compact, not touching the picture's side); hit = a blob in the nearest
row range that has one lies within 0.2 lane widths of the detected centre, miss = it does not, or there is no lane.
PYTHONPATH=. .venv/Scripts/python.exe races/newcar/dash_hit.py [rel ...]"""
import csv, sys; sys.path.insert(0, "races/s14y10")
from concurrent.futures import ProcessPoolExecutor
import cv2, numpy as np
from drives import pipeline
N = "races/newcar/20261221_"
R = {"evening top-left + top": (N + "215836/lap_s14y10", [(3.8, 7.2), (33.4, 35.6), (67.9, 69.8)]), "evening, all on the board": (N + "215836/lap_s14y10", [(2, 8.4), (14.5, 36), (46.5, 69.6), (77, 86.5)]),
     "noon 111534": (N + "111534/lap_s14y10", [(0, 55)]), "noon 104548": (N + "104548/lap", [(0, 21), (33, 56)]),
     "14.12 134620": ("races/s14y6/20261214_134620/lap", [(0, 99)]), "14.12 135125": ("races/s14y6/20261214_135125/lap", [(0, 99)])}


def blobs(g):
    h = cv2.cvtColor(g, cv2.COLOR_BGR2HSV)[230:350]; V = h[..., 2]; L = cv2.medianBlur(V, 91).astype(float)
    pink = (h[..., 0] > 135) & (h[..., 1] > 60); q = cv2.dilate((V < .8 * L).astype(np.uint8), np.ones((3, 1), np.uint8))
    n, _l, s, c = cv2.connectedComponentsWithStats(q, connectivity=8); out = []
    for k in range(1, n):
        x, y, w, hh, a = s[k]
        if a < 90 or a > 2600 or x < 60 or x + w > 580 or w > 110 or hh > 75 or (a < .3 * w * hh and w > 60): continue
        if pink[max(0, y - 4):y + hh + 4, max(0, x - 12):x + w + 12].mean() < .6: continue
        out.append((c[k][1] + 230, c[k][0]))
    return out


def run(a):
    path, rel = a; cv2.setNumThreads(1); p = pipeline("s14y10", det=dict(line_local_rel=rel)); D = p.detector; v = cv2.VideoCapture(path + "/original.mp4"); out = []
    for r in csv.DictReader(open(path + "/debug.csv")):
        ok, im = v.read()
        if not ok: break
        if not r.get("tier"): continue
        t = float(r["time"]); q = p.step(im, t); B = blobs(D.preprocess(im))
        if not B: out.append((t, None)); continue
        y0 = max(b[0] for b in B); near = [b for b in B if b[0] > y0 - 15]; st = q.det.state; w = q.det.width_model
        out.append((t, st is not None and any(abs(np.polyval(st.center_poly, y) - x) < .2 * w[0] * (y - w[1]) for y, x in near)))
    return out


if __name__ == "__main__":
    rels = [float(x) for x in sys.argv[1:]] or [0.0, .75]; P = sorted({v[0] for v in R.values()}); J = [(p, r) for r in rels for p in P]
    with ProcessPoolExecutor(6) as ex: O = dict(zip(J, ex.map(run, J)))
    for n, (p, span) in R.items():
        print(f"{n:28}", " | ".join(f"{r:.2f}: {100 * np.mean(h):3.0f} % of {len(h)}" for r in rels for h in [[x for t, x in O[p, r] if x is not None and any(a <= t <= b for a, b in span)]]))
