"""S14y2: overlay of the ink masks on proc frames. Green = +line_sat_delta ink, red = hue-rule-only ink.
python races/s14y2/ink_overlay.py races/<bundle> <cand> f1,f2,...  -> races/s14y2/ink/<id>_f<n>_<cand>.png"""
import sys
from dataclasses import replace
from pathlib import Path
import cv2, numpy as np
from app.vision.lane_detector import DetectorConfig, LaneDetector
run, cand, frames = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(",")]
cfg = replace(DetectorConfig.from_yaml(), **DetectorConfig.overrides(f"races/s14y2/cands/{cand}.yaml"), polarity="dark_on_light")
det = LaneDetector(cfg)
out = Path("races/s14y2/ink"); out.mkdir(exist_ok=True)
cap = cv2.VideoCapture(f"{run}/original.mp4")
i = 0
while i <= max(frames):
    ok, fr = cap.read()
    if not ok:
        break
    if i in frames:
        det.detect(fr)
        p = det.preprocess(fr)
        y0 = int(det.band_idx.min()); roi = cv2.cvtColor(p[y0:int(det.band_idx.max()) + 1], cv2.COLOR_BGR2HSV)
        hb = det._hue_bands; det._hue_bands = None
        a = det._line_mask_roi(roi, y0) > 0
        det._hue_bands = hb
        b = det._line_mask_roi(roi, y0) > 0 if hb is not None else a
        vis = p.copy(); sub = vis[y0:y0 + roi.shape[0]]
        sub[a & ~(cv2.inRange(roi, np.zeros(3, np.uint8), det._line_hi) > 0)] = (0, 255, 0)
        sub[b & ~a] = (0, 0, 255)
        big = cv2.resize(vis, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
        cv2.imwrite(str(out / f"{run.rstrip('/').split('_')[-1]}_f{i}_{cand}.png"), np.hstack([cv2.resize(p, None, fx=3, fy=3), big]))
        med = [f"{h[0]}" if h else "-" for h in (hb or [])]
        print(i, "hue thr per band", med)
    i += 1
