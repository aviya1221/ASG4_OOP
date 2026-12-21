"""S14y12: the car on the pink board from a FIXED oblique camera (webcam). Homography + one radial term fitted on the board's outline
(100 x 70 cm), car = difference from the median frame, its ground point = bottom of the blob.
python races/newcar/webcam_track.py VIDEO OUT_PREFIX [t ...]   -> OUT.npz (t, p in cm: x across the 70, y down the 100, sign at the right), OUT_top.jpg"""
import sys, cv2, numpy as np
V, OUT = sys.argv[1], sys.argv[2]; K = 8
NEW = [float(z) for z in sys.argv[3:]]                       # video times where the car is looked for afresh (after a hand)
c = cv2.VideoCapture(V); fps, n = c.get(5), int(c.get(7)); W, H = int(c.get(3)), int(c.get(4))
S = []
for i in np.linspace(5, n - 5, 41).astype(int):
    c.set(1, int(i)); ok, f = c.read(); S.append(f) if ok else None
bg = np.median(np.stack(S), 0).astype(np.uint8)
lab = cv2.cvtColor(bg, cv2.COLOR_BGR2LAB); a = cv2.GaussianBlur(lab[..., 1], (0, 0), 3)
_, m = cv2.threshold(a, 0, 255, cv2.THRESH_OTSU); m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((41, 41)))
k = max(cv2.findContours(m, 0, 1)[0], key=cv2.contourArea); hull = cv2.convexHull(k)
q = cv2.approxPolyDP(hull, .03 * cv2.arcLength(hull, True), True).reshape(-1, 2).astype(float)
print("corners", q.tolist()); assert len(q) == 4
q = q[np.argsort(q[:, 1])]; tl, tr = sorted(q[:2].tolist()); bl, br = sorted(q[2:].tolist())
# picture top = board's x 0 (the long straight side), picture right = y 0 end -> see check image
dst = np.float32([[0, 100], [0, 0], [70, 100], [70, 0]]); ctr = np.array([W / 2, H / 2]); sc = W / 2
M0 = cv2.getPerspectiveTransform(np.float32([tl, tr, bl, br]), dst); M0 /= M0[2, 2]
def to_cm(p, x):
    u = (np.asarray(p, float) - ctr) / sc; r2 = (u ** 2).sum(1, keepdims=True); u = u * (1 + x[8] * r2)
    h = np.c_[u, np.ones(len(u))] @ np.r_[x[:8], 1].reshape(3, 3).T; return h[:, :2] / h[:, 2:]
A = np.array([[sc, 0, ctr[0]], [0, sc, ctr[1]], [0, 0, 1.]]); h0 = M0 @ A; h0 /= h0[2, 2]
E = k.reshape(-1, 2)[::5].astype(float); E = E[(E > 3).all(1) & (E[:, 0] < W - 4) & (E[:, 1] < H - 4)]
def res(x):
    p = to_cm(E, x); d = np.stack([p[:, 0], 70 - p[:, 0], p[:, 1], 100 - p[:, 1]], 1); return d[np.arange(len(d)), np.abs(d).argmin(1)]
x = np.r_[h0.ravel()[:8], 0.]; lam = 1e-3
cost = lambda x: np.sum(np.sqrt(1 + (res(x) / .4) ** 2) - 1)
for _ in range(200):                                          # Levenberg-Marquardt, soft L1
    r0 = res(x); w = 1 / np.sqrt(1 + (r0 / .4) ** 2); st = np.maximum(abs(x), 1e-2) * 1e-5
    J = np.stack([(res(x + e) - r0) / e.max() for e in np.diag(st)], 1); N = J.T @ (w[:, None] * J)
    dx = np.linalg.solve(N + lam * np.diag(np.diag(N) + 1e-9), -J.T @ (w * r0))
    if cost(x + dx) < cost(x): x, lam = x + dx, max(lam / 3, 1e-9)
    else: lam = min(lam * 4, 1e6)
print("outline residual cm: before %.2f after %.2f, k1 %.3f" % (np.median(abs(res(np.r_[h0.ravel()[:8], 0.]))), np.median(abs(res(x))), x[8]))
Y, X = np.mgrid[0:100 * K, 0:70 * K] / K                       # inverse: board -> undistorted -> picture
v = np.c_[X.ravel(), Y.ravel(), np.ones(X.size)] @ np.linalg.inv(np.r_[x[:8], 1].reshape(3, 3)).T; v = v[:, :2] / v[:, 2:]; u = v.copy()
for _ in range(30): u = v / (1 + x[8] * (u ** 2).sum(1, keepdims=True))
mp = (u * sc + ctr).reshape(100 * K, 70 * K, 2).astype(np.float32)
top = cv2.remap(bg, mp[..., 0], mp[..., 1], cv2.INTER_AREA); cv2.imwrite(OUT + "_top.jpg", top)
inside = cv2.dilate(cv2.drawContours(np.zeros((H, W), np.uint8), [hull], -1, 255, -1), np.ones((41, 41)))
c.set(1, 0); T, P, B = [], [], []; i = 0; last = None; miss = 0
while True:
    ok, f = c.read()
    if not ok: break
    t = i / fps; i += 1
    d = cv2.GaussianBlur(cv2.absdiff(f, bg).max(2), (0, 0), 2); mm = ((d > 40) & (inside > 0)).astype(np.uint8)
    mm = cv2.morphologyEx(mm, cv2.MORPH_CLOSE, np.ones((13, 13))); cs = [z for z in cv2.findContours(mm, 0, 1)[0] if 500 < cv2.contourArea(z) < 14000]    # a hand / shoe is larger
    T.append(t)
    if NEW and t >= NEW[0]: last, miss = None, 0; NEW.pop(0); cs = [max(cs, key=cv2.contourArea)]
    best = None
    for z in cs:                                              # the car = the blob next to where it was (a shoe stands elsewhere)
        bx, by, bw, bh = cv2.boundingRect(z); g = to_cm([[bx + bw / 2, by + bh * .8]], x)[0]
        dist = 0 if last is None else np.hypot(*(g - last))
        if (last is None or dist < 3 + .5 * miss) and (best is None or dist < best[0]): best = (dist, g, cv2.contourArea(z))
    if best is None: P.append((np.nan, np.nan)); B.append(0); miss += 1; continue
    last, miss = best[1], 0; P.append(best[1]); B.append(best[2])
np.savez(OUT + ".npz", t=np.array(T), p=np.array(P), area=np.array(B)); print("frames", i, "found", np.isfinite(np.array(P)[:, 0]).sum())
