"""S14y6: radius / speed of the full-lock circles from the phone video (top view), board = 100 x 70 cm.
Each frame is registered to a reference frame (ORB + homography), the reference to the board corners; the car is the
difference from the median board. python races/s14y6/phone_circles.py VIDEO REF_S out.jpg"""
import sys, cv2, numpy as np
V, REF, OUT = sys.argv[1], float(sys.argv[2]), sys.argv[3]
K = 8                                                         # px per cm
W, H = 70 * K, 100 * K
c = cv2.VideoCapture(V); fps = c.get(5); n = int(c.get(7))
F = []
while (r := c.read())[0]:
    F.append(cv2.resize(r[1], None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA) if len(F) % 2 == 0 else None)
def board(f):
    h = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
    m = (((h[..., 0] > 160) | (h[..., 0] < 8)) & (h[..., 1] > 70)).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((25, 25)))
    return max(cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)
i0 = int(REF * fps) // 2 * 2
k = board(F[i0]); q = cv2.approxPolyDP(cv2.convexHull(k), 0.03 * cv2.arcLength(k, True), True).reshape(-1, 2).astype(np.float32)
print("ref", i0, "corners", q.tolist(), "frame", F[i0].shape)
assert len(q) == 4
q = q[np.argsort(q[:, 1])]; tl, tr = sorted(q[:2].tolist()); bl, br = sorted(q[2:].tolist())
M0 = cv2.getPerspectiveTransform(np.float32([tl, tr, bl, br]), np.float32([[0, 0], [W, 0], [0, H], [W, H]]))
orb = cv2.ORB_create(3000); g = lambda f: cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
mask = cv2.drawContours(np.zeros(F[i0].shape[:2], np.uint8), [cv2.convexHull(k)], -1, 255, -1)
k0, d0 = orb.detectAndCompute(g(F[i0]), mask); bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
WP, TM = [], []
for i in range(0, len(F), 2):
    k1, d1 = orb.detectAndCompute(g(F[i]), None)
    m = sorted(bf.match(d1, d0), key=lambda x: x.distance)[:600]
    A, inl = cv2.findHomography(np.float32([k1[x.queryIdx].pt for x in m]), np.float32([k0[x.trainIdx].pt for x in m]), cv2.RANSAC, 2.5)
    if A is None or inl.sum() < 40:
        continue
    WP.append(cv2.warpPerspective(F[i], M0 @ A, (W, H))); TM.append(i / fps)
TM = np.array(TM); bg = np.median(np.stack(WP[::12]), 0).astype(np.uint8)
P = []
for w in WP:
    d = cv2.absdiff(w, bg).max(2); d = cv2.GaussianBlur(d, (0, 0), 3); m = (d > 35).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15))); cs = [x for x in cv2.findContours(m, 0, 1)[0] if 250 < cv2.contourArea(x) < 9000]
    if not cs: P.append((np.nan, np.nan)); continue
    x = max(cs, key=cv2.contourArea); mo = cv2.moments(x); P.append((mo["m10"] / mo["m00"] / K, mo["m01"] / mo["m00"] / K))
P = np.array(P); np.savez(OUT + ".npz", t=TM, p=P)
print("registered", len(WP), "car found", np.isfinite(P[:, 0]).sum())
sp = np.hypot(*np.gradient(P, axis=0).T) / np.gradient(TM); print("speed cm/s per 2 s", [(a, round(float(np.nanmedian(sp[(TM >= a) & (TM < a + 2)])), 1)) for a in range(0, int(TM[-1]), 2)])
cv2.imwrite(OUT + '.board.png', bg)                           # the board from above, true shape, K px per cm
im = bg.copy()
for (x, y), t in zip(P, TM):
    if np.isfinite(x): cv2.circle(im, (int(x * K), int(y * K)), 2, (255, 0, 0) if t < 55 else (0, 180, 0), -1)
cv2.imwrite(OUT, im)
