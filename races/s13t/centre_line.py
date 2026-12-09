"""S13t: dashed centre line of board #2 from one phone frame (full-res px), chained into a closed loop.
python races/s13t/centre_line.py PHONE.mp4 T_S OUT.csv PLOT.jpg"""
import csv, sys
import cv2, numpy as np
src, t, out, plot = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4]
c = cv2.VideoCapture(src); c.set(cv2.CAP_PROP_POS_FRAMES, int(t * c.get(5))); ok, f = c.read()
g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
bg = cv2.medianBlur(g, 51)
ink = ((bg.astype(int) - g) > 40).astype(np.uint8) * 255
# board #2 corners in the 1080x1920 phone frame (read off frame 1 s; the phone stays put), shrunk 50 px:
# the board's top-left is shaded, so a brightness mask loses the corner dashes there
board = np.zeros_like(g); cv2.fillPoly(board, [np.int32([[180, 94], [1010, 140], [1020, 1260], [134, 1280]])], 1)
ink &= board * 255
nl, lab, st, cen = cv2.connectedComponentsWithStats(ink)
d = [cen[j] for j in range(1, nl) if 40 < st[j, 4] < 1500 and max(st[j, 2], st[j, 3]) < 90]
d = np.array(d); print('dashes', len(d))
# chain: nearest neighbour with heading prediction, start at the leftmost-middle dash
used = np.zeros(len(d), bool); i = int(np.argmin(np.hypot(d[:, 0] - 200, d[:, 1] - 900))); chain = [i]; used[i] = True   # start: left straight, below the car
head = np.array([0, -1.0])
while True:
    p = d[chain[-1]]; v = d - p; dist = np.hypot(*v.T); ok = (~used) & (dist < 220)
    if not ok.any(): break
    cosang = (v @ head) / np.maximum(dist, 1e-6)
    cost = dist * (2 - cosang); cost[~ok] = np.inf; cost[cosang < 0.2] = np.inf
    if not np.isfinite(cost).any(): break
    j = int(np.argmin(cost)); head = v[j] / dist[j]; chain.append(j); used[j] = True
P = d[chain]; print((P//2).astype(int).tolist()); print('chained', len(P), 'gap to start', np.hypot(*(P[-1] - P[0])))
# resample closed loop every 5 px, periodic smoothing
P = np.vstack([P, P[:1]]); seg = np.hypot(*np.diff(P, axis=0).T); s = np.r_[0, np.cumsum(seg)]
ss = np.arange(0, s[-1], 5.0); Q = np.c_[np.interp(ss, s, P[:, 0]), np.interp(ss, s, P[:, 1])]
k = 7; ker = np.ones(k) / k; Q = np.c_[[np.convolve(np.r_[q[-k:], q, q[:k]], ker, 'same')[k:-k] for q in Q.T]].T
w = csv.writer(open(out, 'w', newline='')); w.writerow(['s_px', 'x', 'y']); w.writerows([(a, *q) for a, q in zip(ss, Q)])
for j, q in enumerate(Q):
    cv2.circle(f, (int(q[0]), int(q[1])), 3, (0, 0, 255) if j else (0, 255, 0), -1)
    if j % 100 == 0: cv2.putText(f, str(j * 5), (int(q[0]) + 8, int(q[1])), 0, 1.2, (255, 0, 0), 3)
cv2.imwrite(plot, cv2.resize(f, (540, 960))); print('loop length px', ss[-1])
