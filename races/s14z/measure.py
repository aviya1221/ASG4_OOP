"""S14z: HSV of the scan bands on the friend's recording: paper level (V p75, S p50 / p75 / p90) per band,
and the share of pixels that pass the dark test vs a saturation test S >= paper S p75 + d."""
import sys
import cv2
import numpy as np
from app.vision.lane_detector import LaneDetector
run = sys.argv[1]
frames = [int(v) for v in sys.argv[2].split(",")]
det = LaneDetector()
cap = cv2.VideoCapture(f"{run}/original.mp4")
i = -1
while True:
    ok, f = cap.read()
    if not ok:
        break
    i += 1
    if i not in frames:
        continue
    p = det.preprocess(f)
    hsv = cv2.cvtColor(p[det.band_idx.ravel()], cv2.COLOR_BGR2HSV).reshape(len(det.rows), -1, 640, 3)
    V, S, H = hsv[..., 2].astype(float), hsv[..., 1].astype(float), hsv[..., 0].astype(float)
    pv = np.percentile(V, 75)
    print(f"f{i}: paper V p75 {pv:.0f}  S p50/p75/p90/p98 {np.percentile(S,50):.0f}/{np.percentile(S,75):.0f}/{np.percentile(S,90):.0f}/{np.percentile(S,98):.0f}")
    for b in (0, 4, 8, 13):
        s, v, h = S[b], V[b], H[b]
        print(f"   band {b} row {det.rows[b]}: S p50 {np.percentile(s,50):.0f} p90 {np.percentile(s,90):.0f} p99 {np.percentile(s,99):.0f}"
              f" | dark {np.mean(v <= 0.55 * pv):.3f} | S>=60 {np.mean(s >= 60):.3f} S>=80 {np.mean(s >= 80):.3f}"
              f" | hue of S>=80 med {np.median(h[s >= 80]) if (s >= 80).any() else -1:.0f}")
