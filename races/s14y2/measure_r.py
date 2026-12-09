"""S14y2: per scan band paper hue consistency R (circular resultant length of H over pixels within +-15 S of
the band median S; 1 = one hue, 0 = spread) on a recording, every 10th frame. python races/s14y2/measure_r.py <bundle>"""
import sys
from dataclasses import replace
import cv2, numpy as np
from app.vision.lane_detector import DetectorConfig, LaneDetector
cfg = replace(DetectorConfig.from_yaml(), polarity="dark_on_light")
det = LaneDetector(cfg)
cap = cv2.VideoCapture(f"{sys.argv[1]}/original.mp4")
R, i = [], 0
while True:
    ok, fr = cap.read()
    if not ok:
        break
    if i % 10 == 0:
        hsv = cv2.cvtColor(det.preprocess(fr)[det.band_idx.ravel()], cv2.COLOR_BGR2HSV)
        n = len(det.rows)
        H = hsv[..., 0].reshape(n, -1)[:, ::4].astype(float); S = hsv[..., 1].reshape(n, -1)[:, ::4].astype(float)
        med = np.median(S, axis=1)
        r = []
        for b in range(n):
            sel = (np.abs(S[b] - med[b]) <= 15) & (med[b] >= 20)
            a = H[b][sel] * np.pi / 90
            r.append(np.hypot(np.cos(a).mean(), np.sin(a).mean()) if sel.any() else np.nan)
        R.append(r)
    i += 1
R = np.array(R)
print(sys.argv[1].split("_")[-1], "R p50 / p90 / p99 over active bands:", np.round(np.nanpercentile(R, [50, 90, 99]), 3),
      "share R>=0.9:", round(float(np.nanmean(R >= 0.9)), 3), "R>=0.95:", round(float(np.nanmean(R >= 0.95)), 3))
