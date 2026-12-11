"""S14z: pixels the saturation test adds to the line mask (not dark): H / S / V (V as x paper p75) per recording."""
import sys
import cv2
import numpy as np
from app.vision.lane_detector import LaneDetector, DetectorConfig
from dataclasses import replace
run, step = sys.argv[1], int(sys.argv[2])
delta = float(sys.argv[3]) if len(sys.argv) > 3 else 60
det = LaneDetector(replace(DetectorConfig.from_yaml(), polarity="dark_on_light", line_sat_delta=delta))
cap = cv2.VideoCapture(f"{run}/original.mp4")
i, H, S, V, n = -1, [], [], [], 0
while True:
    ok, f = cap.read()
    if not ok:
        break
    i += 1
    if i % step:
        continue
    p = det.preprocess(f)
    hsv = cv2.cvtColor(p[det.band_idx.ravel()], cv2.COLOR_BGR2HSV)
    line, _ = det._paint_masks(hsv, hsv)
    dark = cv2.inRange(hsv, np.zeros(3, np.uint8), det._line_hi)
    new = (line > 0) & (dark == 0)
    pv = det._line_hi[2] / det.cfg.line_v_rel
    H += hsv[..., 0][new].tolist(); S += hsv[..., 1][new].tolist(); V += (hsv[..., 2][new] / pv).tolist()
    n += hsv.shape[0] * hsv.shape[1]
H, S, V = map(np.array, (H, S, V))
print(f"{run}: new ink share {len(H) / max(n, 1):.4f}")
if len(H):
    for name, a in (("H", H), ("S", S), ("V/paper", V)):
        print(f"  {name}: p10 {np.percentile(a, 10):.2f} p50 {np.percentile(a, 50):.2f} p90 {np.percentile(a, 90):.2f}")
    print("  hue hist (bins of 10):", np.histogram(H, bins=18, range=(0, 180))[0].tolist())
