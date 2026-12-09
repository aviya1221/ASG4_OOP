"""S14y2: per scan band paper S median / paper hue (line_hue_delta rule) on a recording, every 10th frame.
python races/s14y2/measure_hue.py races/<bundle> [config]"""
import sys
from dataclasses import replace
import cv2, numpy as np
from app.vision.lane_detector import DetectorConfig, LaneDetector
run = sys.argv[1]
cfg = replace(DetectorConfig.from_yaml(), **DetectorConfig.overrides(sys.argv[2] if len(sys.argv) > 2 else
              "races/s14y2/cands/h30.yaml"), polarity="dark_on_light")
det = LaneDetector(cfg)
cap = cv2.VideoCapture(f"{run}/original.mp4")
meds, act, inkf, hues = [], [], [], []
i = 0
while True:
    ok, fr = cap.read()
    if not ok:
        break
    if i % 10 == 0:
        det.detect(fr)
        p = det.preprocess(fr)
        hsv = cv2.cvtColor(p[det.band_idx.ravel()], cv2.COLOR_BGR2HSV)
        n = len(det.rows)
        S = hsv[..., 1].reshape(n, -1)
        meds.append(np.median(S, axis=1))
        hb = det._hue_bands
        act.append([h is not None for h in hb])
        inkf.append(float((det._hue_over(hsv, [(b * (hsv.shape[0] // n), (b + 1) * (hsv.shape[0] // n), b) for b in range(n)]) > 0).mean()))
    i += 1
meds, act = np.array(meds), np.array(act)
print(run, "frames", len(meds))
print("band med S p10/50/90 near->far:", [f"{a:.0f}/{b:.0f}/{c:.0f}" for a, b, c in zip(*np.percentile(meds, [10, 50, 90], axis=0))])
print("hue rule active share per band:", np.round(act.mean(axis=0), 2))
print("hue-ink pixel share of bands p50/p90/max:", np.round(np.percentile(inkf, [50, 90, 100]), 4))
