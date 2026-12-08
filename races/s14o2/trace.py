"""S14o2 root cause: per frame, detector vs filter vs edge tracker in a frame window.

Usage: .venv/Scripts/python.exe races/s14o2/trace.py <run> <lo> <hi> [config]
Columns: frame, det tier / conf / n L C R / chain, det e_far (detector centre at far_row, lane widths),
filter tier / conf / e_far, tracker mode / n_trusted / turn / last_ef / _new_turn,_new_turn_n, wheel.
"""
import csv
import sys
from pathlib import Path

import cv2

from app.pipeline import Pipeline
from app.tools.replay_race import load_debug, race_start
from app.web.server import controller_cfgs

run, lo, hi = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
cfg = Path(sys.argv[4]) if len(sys.argv) > 4 else Path("app/control/config/tuned_real_comp_crawl_s14z.yaml")
rows = {int(r["frame"]): r for r in load_debug(run)}
start = race_start(rows)
pipe = Pipeline(**controller_cfgs(cfg, "pd"))
dc = pipe.detector.cfg
fs = (dc.far_row - dc.vp_y) / max(dc.near_row - dc.vp_y, 1.0)
cap = cv2.VideoCapture(str(run / "original.mp4"))
i = -1


def ef(s, w):
    if s is None or not w:
        return float("nan")
    return (s.center_x(dc.far_row) - dc.cam_x) / max(w * fs, 1.0)


while True:
    ok, frame = cap.read()
    if not ok:
        break
    i += 1
    if i > hi:
        break
    r = rows.get(i)
    if r is None or i < start:
        continue
    st = pipe.step(frame, float(r["time"]))
    if i < lo:
        continue
    d, et, w = st.det, pipe.edge_track, pipe.filter.width
    ds = d.state
    fl = pipe.filter
    print(f"f{i} det t{ds.fallback_tier if ds else '-'} c{ds.confidence if ds else 0:.2f} "
          f"n{len(d.line_pts[0])}/{len(d.line_pts[1])}/{len(d.line_pts[2])} "
          f"ef{ef(ds, w):+.2f} | filt t{st.track['filt_tier']} c{float(st.track['filt_conf'] or 0):.2f} | "
          f"et {et.mode:5s} fl{int(et.flipped)} v{len(et._votes)} nt{et.n_trusted} turn{et.turn:+.0f} last_ef{et.last_ef:+.2f} "
          f"new{et._new_turn:+.0f}x{et._new_turn_n} | out_ef{ef(st.state, w):+.2f} W{st.cmd.wheel:.0f}")
