"""S13t figure: board #2 (reference frame) with the car's phone-tracked path per pass of bends X and Y (video 2)."""
import csv, sys
import cv2, numpy as np
sys.path.insert(0, 'races/s13t')
c = cv2.VideoCapture('races/20261209_174604.mp4'); c.set(1, int(1.0 * c.get(5))); ok, img = c.read()
img = cv2.addWeighted(img, 0.55, np.full_like(img, 255), 0.45, 0)
R = list(csv.DictReader(open('races/s13t/work/reg_20261209_174604.csv')))
passes = [('X pass 1: EXIT', 8.4, 11.8, (0, 0, 230)), ('X pass 2: ok', 35.8, 41.0, (0, 170, 0)),
          ('Y pass 1: EXIT', 20.9, 26.2, (0, 120, 255)), ('Y pass 2: EXIT', 45.8, 49.6, (200, 0, 200))]
for k, (name, a, b, col) in enumerate(passes):
    pts = [(float(r['x1']), float(r['y1'])) for r in R if r['x1'] and a <= float(r['t']) <= b]
    for p, q in zip(pts, pts[1:]):
        if np.hypot(p[0] - q[0], p[1] - q[1]) < 120: cv2.line(img, tuple(map(int, p)), tuple(map(int, q)), col, 7)
    if pts: cv2.circle(img, tuple(map(int, pts[-1])), 16, col, -1)
    cv2.putText(img, name, (40, 1450 + 70 * k), 0, 1.8, col, 5)
cv2.putText(img, 'X', (1000, 1000), 0, 3, (0, 0, 0), 8); cv2.putText(img, 'Y', (1000, 250), 0, 3, (0, 0, 0), 8)
cv2.putText(img, 'video 2 (driving direction: down the left side)', (40, 1750), 0, 1.3, (0, 0, 0), 3)
cv2.imwrite('races/s13t/s13t_passes.jpg', cv2.resize(img[:1800], (675, 1125)))
