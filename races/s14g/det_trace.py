"""S14g2: per frame the DETECTOR's own centre (before the filter) vs the filter's, in lane widths at near / mid / far
rows, + points per line. python races/s14g/det_trace.py RUN CFG F0 F1"""
import sys
from pathlib import Path
import cv2
sys.path.insert(0, '.')
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start
run, cfg, f0, f1 = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
rows = {int(r['frame']): r for r in load_debug(Path(run))}
start = race_start(rows)
pipe = Pipeline(**controller_cfgs(Path(cfg), 'pd'))
et = pipe.edge_track
dc = et.dc
cap = cv2.VideoCapture(f'{run}/original.mp4'); i = -1
while True:
    ok, fr = cap.read(); i += 1
    if not ok or i > f1: break
    r = rows.get(i)
    if r is None or i < start: continue
    fs = {}
    orig = et._step
    def spy(det, state, t, width):
        fs['det'], fs['st'], fs['w'] = det, state, width
        return orig(det, state, t, width)
    et._step = spy
    st = pipe.step(fr, float(r['time']))
    et._step = orig
    if i < f0: continue
    d, s, w = fs['det'], fs['st'], fs['w']
    sc = et._far_scale()
    def e(state, row, k):
        return (state.center_x(row) - dc.cam_x) / max(w * k, 1.0) if state is not None else float('nan')
    km = (dc.mid_row - dc.vp_y) / max(dc.near_row - dc.vp_y, 1.0)
    ds = d.state
    print(f"{i} det t{ds.fallback_tier if ds else -1} vis{''.join('LCR'[j] if ds and ds.visible[j] else '-' for j in range(3))} "
          f"n {len(d.line_pts[0])}/{len(d.line_pts[1])}/{len(d.line_pts[2])} "
          f"det n/m/f {e(ds, dc.near_row, 1):+.2f} {e(ds, dc.mid_row, km):+.2f} {e(ds, dc.far_row, sc):+.2f} | "
          f"filt t{s.fallback_tier if s else -1} c{s.confidence if s else 0:.2f} n/m/f {e(s, dc.near_row, 1):+.2f} {e(s, dc.mid_row, km):+.2f} {e(s, dc.far_row, sc):+.2f} "
          f"-> {et.mode} turn {et.turn:+.0f} wheel {st.cmd.wheel:.0f}")
