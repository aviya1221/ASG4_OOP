"""S13t: handheld phone video -> yellow cars in board #2's reference frame (video 2 at 1 s, full-res px).
Each frame (every STEP s) is registered to the reference by ORB + RANSAC homography on the board drawing,
so camera motion / rotation drops out. Writes t, inliers, then up to 2 blobs: x, y (ref px), area.
python races/s13t/reg_track.py PHONE.mp4 OUT.csv [STEP]"""
import csv, sys
import cv2, numpy as np
REF, REF_T = 'races/20261209_174604.mp4', 1.0
BOARD = np.int32([[130, 44], [1060, 90], [1070, 1310], [84, 1330]])     # board #2 in the reference frame
SC = 0.5
BIG = np.float32([[-20, -110], [1210, -60], [1220, 1460], [-70, 1480]])   # BOARD grown by ~150 px
def grab(cap, t):
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * cap.get(5))); return cap.read()
orb = cv2.ORB_create(5000)
r = grab(cv2.VideoCapture(REF), REF_T)[1]; rg = cv2.cvtColor(cv2.resize(r, None, fx=SC, fy=SC), cv2.COLOR_BGR2GRAY)
m = np.zeros_like(rg); cv2.fillPoly(m, [np.int32(BOARD * SC)], 255)
kr, dr = orb.detectAndCompute(rg, m)
bf = cv2.BFMatcher(cv2.NORM_HAMMING)
src, out = sys.argv[1], sys.argv[2]; step = float(sys.argv[3]) if len(sys.argv) > 3 else 0.1
cap = cv2.VideoCapture(src); fps = cap.get(5); n = int(cap.get(7)); k = max(1, round(step * fps)); rows = []
for i in range(0, n, k):
    cap.set(cv2.CAP_PROP_POS_FRAMES, i); ok, f = cap.read()
    if not ok: break
    small = cv2.resize(f, None, fx=SC, fy=SC); g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    kf, df = orb.detectAndCompute(g, None); H = None; inl = 0
    if df is not None and len(kf) > 20:
        mm = [a for a, b in (p for p in bf.knnMatch(df, dr, k=2) if len(p) == 2) if a.distance < 0.75 * b.distance]
        if len(mm) >= 12:
            H, msk = cv2.findHomography(np.float32([kf[a.queryIdx].pt for a in mm]), np.float32([kr[a.trainIdx].pt for a in mm]), cv2.RANSAC, 4.0)
            inl = int(msk.sum()) if msk is not None else 0
    hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
    ym = cv2.morphologyEx(cv2.inRange(hsv, (8, 70, 110), (35, 255, 255)), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))   # the car: H 14-17, S 84-140
    blue = cv2.inRange(hsv, (110, 60, 180), (140, 255, 255))   # LED glow: H 124-135, S 55-127, V 206-255
    nl, lab, st, cen = cv2.connectedComponentsWithStats(ym)
    row = [round(i / fps, 3), inl]; blobs = []
    if H is not None and inl >= 15:
        for j in range(1, nl):
            if not 300 < st[j, 4] < 5000: continue   # the car is ~40 x 40 px of yellow
            x0, y0, bw, bh = st[j, :4]; pad = 40                                   # the car's blue LEDs sit beside the body
            if blue[max(0, y0 - pad):y0 + bh + pad, max(0, x0 - pad):x0 + bw + pad].sum() / 255 < 40: continue
            p = cv2.perspectiveTransform(np.float32([[cen[j] * SC]]), H)[0, 0] / SC
            if cv2.pointPolygonTest(BIG, (float(p[0]), float(p[1])), True) >= 0: blobs.append((st[j, 4], p))   # on the board or <= 150 px off it
    for a, p in sorted(blobs, key=lambda b: -b[0])[:2]: row += [round(p[0], 1), round(p[1], 1), a]
    rows.append(row)
w = csv.writer(open(out, 'w', newline='')); w.writerow(['t', 'inl', 'x1', 'y1', 'a1', 'x2', 'y2', 'a2']); w.writerows(rows)
print(out, len(rows), 'registered', sum(r[1] >= 15 for r in rows), 'two blobs', sum(len(r) > 5 for r in rows))
