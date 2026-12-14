"""S14y9 car block 2026-12-14: the car's path on x_pink from a phone video and the phone / log time offset.
PYTHONPATH=. python races/s14y9/block_path.py PHONE.mp4 LAP_DIR REF_S OUT.npz   (car = the yellow body; frames registered by ORB)"""
import csv, sys
import cv2, numpy as np
from app.sim import track_gen

V, LAP, REF, OUT = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
K = 8; W, H = 70 * K, 100 * K
c = cv2.VideoCapture(V); fps = c.get(5)
half = lambda f: cv2.resize(f, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
g = lambda f: cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)


def board(f):
    h = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
    m = (((h[..., 0] > 155) | (h[..., 0] < 8)) & (h[..., 1] > 60)).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((25, 25)))
    return max(cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)


c.set(1, int(REF * fps)); ref = half(c.read()[1]); k = board(ref)
q = cv2.approxPolyDP(cv2.convexHull(k), 0.03 * cv2.arcLength(k, True), True).reshape(-1, 2).astype(np.float32); assert len(q) == 4, q
q = q[np.argsort(q[:, 1])]; tl, tr_ = sorted(q[:2].tolist()); bl, br = sorted(q[2:].tolist())
M0 = cv2.getPerspectiveTransform(np.float32([tl, tr_, bl, br]), np.float32([[0, 0], [W, 0], [0, H], [W, H]]))
orb = cv2.ORB_create(2500); bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
k0, d0 = orb.detectAndCompute(g(ref), cv2.drawContours(np.zeros(ref.shape[:2], np.uint8), [cv2.convexHull(k)], -1, 255, -1))
c.set(1, 0); T, P, i = [], [], -1
while True:
    ok, f = c.read(); i += 1
    if not ok:
        break
    if i % 2:
        continue
    f = half(f); k1, d1 = orb.detectAndCompute(g(f), None); T.append(i / fps); P.append((np.nan, np.nan))
    if d1 is None:
        continue
    m = sorted(bf.match(d1, d0), key=lambda x: x.distance)[:600]
    if len(m) < 40:
        continue
    A, inl = cv2.findHomography(np.float32([k1[x.queryIdx].pt for x in m]), np.float32([k0[x.trainIdx].pt for x in m]), cv2.RANSAC, 2.5)
    if A is None or inl.sum() < 40:
        continue
    w = cv2.cvtColor(cv2.warpPerspective(f, M0 @ A, (W, H)), cv2.COLOR_BGR2HSV)
    y = ((w[..., 0] > 16) & (w[..., 0] < 38) & (w[..., 1] > 70) & (w[..., 2] > 90)).astype(np.uint8)
    y = cv2.morphologyEx(y, cv2.MORPH_CLOSE, np.ones((15, 15)))
    n, _, st, ce = cv2.connectedComponentsWithStats(y, 8)
    if n > 1:
        j = 1 + int(np.argmax(st[1:, 4]))
        if 120 < st[j, 4] < 3000:
            P[-1] = tuple(ce[j] / K)
T, P = np.array(T), np.array(P); trk = track_gen.get_track("x_pink"); best = None
for name, Q in (("as is", P), ("180", np.array([70, 100]) - P)):
    X = np.c_[Q[:, 0], 100 - Q[:, 1]] / 100
    lat = np.array([abs(trk.project(x)[2]) if np.isfinite(x[0]) else np.nan for x in X])
    if best is None or np.nanmedian(lat) < best[0]:
        best = (np.nanmedian(lat), name, X)
X = best[2]
gt = np.arange(0, T[-1], .1); G = np.full((len(gt), 2), np.nan)
for n, a in enumerate(gt):
    m = np.isfinite(X[:, 0]) & (abs(T - a) < .2)
    if m.sum() >= 3:
        G[n] = np.median(X[m], 0)
v = np.full(len(gt), np.nan); v[2:-2] = np.hypot(*(G[4:] - G[:-4]).T) / .4
L = list(csv.DictReader(open(LAP + "/telemetry.csv"))); lt = np.array([float(r["time"]) for r in L]); sp = np.array([float(r["speed"]) for r in L])
R = []
for off in np.arange(-5, 25, .1):                       # phone time = log time + off
    s = np.interp(gt - off, lt, sp, left=np.nan, right=np.nan); m = np.isfinite(s) & np.isfinite(v) & (v < .5)
    if m.sum() > 200:
        R.append((np.corrcoef(s[m] > 1, v[m] > .02)[0, 1], off))
R.sort(reverse=True); off = R[0][1]
print(V, "orientation", best[1], "median |lat| cm %.1f" % (100 * best[0]), "found %d / %d" % (np.isfinite(P[:, 0]).sum(), len(P)), "offset best", [(round(a, 3), round(b, 1)) for a, b in R[:6]])
np.savez(OUT, t=gt, X=G, v=v, off=off)
