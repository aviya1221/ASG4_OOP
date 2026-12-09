"""S14z2: detector ms per frame, dash_piece_guard off vs on (on top of the _s14z2 detector keys), frames 400-1000.
Usage: .venv/Scripts/python.exe races/s14z2/timing.py races/<bundle>   (run on an idle CPU)"""
import sys
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.vision.lane_detector import DetectorConfig, LaneDetector  # noqa: E402

base = replace(DetectorConfig.from_yaml(), polarity="dark_on_light", dash_solid_guard=True, guard_warm_dark=True,
               auto_rule="contrast", line_sat_delta=90.0)
frames = []
cap = cv2.VideoCapture(f"{sys.argv[1]}/original.mp4")
i = 0
while len(frames) < 600:
    ok, f = cap.read()
    if not ok:
        break
    i += 1
    if i >= 400:
        frames.append(f)
for rep in range(2):
    for name, cfg in (("off", base), ("piece", replace(base, dash_piece_guard=True)), ("piece_ink", replace(base, dash_piece_guard=True, piece_ink=0.5))):
        det = LaneDetector(cfg)
        ms = [det.detect(f).ms for f in frames]
        print(f"{name}: median {np.median(ms):.2f} ms p95 {np.percentile(ms, 95):.2f}")
