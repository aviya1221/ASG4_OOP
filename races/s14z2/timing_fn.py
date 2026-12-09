"""S14z2: wall time of _line_pieces alone per frame (frames 400-1000), piece_ink 0 and 0.5.
Usage: .venv/Scripts/python.exe races/s14z2/timing_fn.py races/<bundle>"""
import sys
import time
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.vision.lane_detector import DetectorConfig, LaneDetector  # noqa: E402

base = replace(DetectorConfig.from_yaml(), polarity="dark_on_light", dash_solid_guard=True, guard_warm_dark=True,
               auto_rule="contrast", line_sat_delta=90.0, dash_piece_guard=True)
frames, i = [], 0
cap = cv2.VideoCapture(f"{sys.argv[1]}/original.mp4")
while len(frames) < 600:
    ok, f = cap.read()
    if not ok:
        break
    i += 1
    if i >= 400:
        frames.append(f)
for ink in (0.0, 0.5):
    det = LaneDetector(replace(base, piece_ink=ink))
    orig, ts = det._line_pieces, []

    def timed(model, orig=orig, ts=ts):
        t = time.perf_counter()
        out = orig(model)
        ts.append(time.perf_counter() - t)
        return out
    det._line_pieces = timed
    tot = []
    for f in frames:
        ts.clear()
        det.detect(f)
        tot.append(sum(ts) * 1e3)
    print(f"piece_ink {ink}: _line_pieces median {np.median(tot):.2f} ms p95 {np.percentile(tot, 95):.2f} max {max(tot):.2f}")
