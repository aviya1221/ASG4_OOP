"""S14g4: edge tracker state per frame (mode, turn, n_trusted, flipped, votes, out_of_reach, filter e_far / lat).
python races/s14g/et_trace.py RUN CFG F0 F1"""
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
fs = {}
orig = et._step
def spy(det, state, t, width):
    fs['det'], fs['st'], fs['w'] = det, state, width
    fs['tr'] = et._trusted(det, state)
    return orig(det, state, t, width)
et._step = spy
cap = cv2.VideoCapture(f'{run}/original.mp4'); i = -1
while True:
    ok, fr = cap.read(); i += 1
    if not ok or i > f1: break
    r = rows.get(i)
    if r is None or i < start: continue
    fs.clear()
    st = pipe.step(fr, float(r['time']))
    if i < f0 or 'st' not in fs: continue
    s, d, w = fs['st'], fs['det'], fs['w']
    ef = (s.center_x(et.dc.far_row) - et.dc.cam_x) / max(w * et._far_scale(), 1.0) if s is not None else float('nan')
    print(f"{i} {et.mode} turn {et.turn:+.0f} trusted {int(fs['tr'])} n_tr {et.n_trusted} new {et._new_turn:+.0f}x{et._new_turn_n} flipped {int(et.flipped)} votes {len(et._votes)} mid {int(et._mid)} reach {int(et.out_of_reach)}"
          f" | filt t{s.fallback_tier if s else -1} c{s.confidence if s else 0:.2f} lat {s.lateral_err if s else 0:+.2f} ef {ef:+.2f} det t{d.state.fallback_tier if d.state else -1} wheel {st.cmd.wheel:.0f}")
