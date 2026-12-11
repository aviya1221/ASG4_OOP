"""S14z: detector ms per frame, line_sat_delta 0 vs 90 (dark_on_light), first N frames of a recording."""
import sys
from dataclasses import replace
import cv2
import numpy as np
from app.vision.lane_detector import DetectorConfig, LaneDetector
base = replace(DetectorConfig.from_yaml(), polarity="dark_on_light", dash_solid_guard=True, guard_warm_dark=True)
frames = []
cap = cv2.VideoCapture(f"{sys.argv[1]}/original.mp4")
while len(frames) < 400:
    ok, f = cap.read()
    if not ok:
        break
    frames.append(f)
for name, cfg in (("off", base), ("sat90", replace(base, line_sat_delta=90.0))):
    det = LaneDetector(cfg)
    ms = [det.detect(f).ms for f in frames]
    print(f"{name}: median {np.median(ms):.2f} ms p95 {np.percentile(ms, 95):.2f}")
