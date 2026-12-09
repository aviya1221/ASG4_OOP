"""S14g: per frame the edge tracker's own far e_far (lane widths) + mode/turn. python races/s14g/ef_trace.py RUN CFG F0 F1"""
import csv, sys
import cv2
sys.path.insert(0, '.')
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start
run, cfg, f0, f1 = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
rows = {int(r['frame']): r for r in load_debug(__import__('pathlib').Path(run))}
start = race_start(rows)
pipe = Pipeline(**controller_cfgs(__import__('pathlib').Path(cfg), 'pd'))
et = pipe.edge_track
cap = cv2.VideoCapture(f'{run}/original.mp4'); i = -1
while True:
    ok, fr = cap.read(); i += 1
    if not ok or i > f1: break
    r = rows.get(i)
    if r is None or i < start: continue
    fs = {}
    orig = et._step
    def spy(det, state, t, width):
        fs['ef'] = ((state.center_x(et.dc.far_row) - et.dc.cam_x) / max(width * et._far_scale(), 1.0)) if state is not None else float('nan')
        fs['lat'] = state.lateral_err if state is not None else float('nan')
        fs['tier'] = state.fallback_tier if state is not None else -1
        fs['conf'] = state.confidence if state is not None else 0
        fs['dt'] = det.state.fallback_tier if det.state is not None else -1
        return orig(det, state, t, width)
    et._step = spy
    st = pipe.step(fr, float(r['time']))
    et._step = orig
    if i >= f0:
        print(f"{i} filt t{fs['tier']} c{fs['conf']:.2f} det t{fs['dt']} ef {fs['ef']:+.2f} lat {fs['lat']:+.2f} -> {et.mode} ntr {et.n_trusted} turn {et.turn:+.0f} oor {int(getattr(et,'out_of_reach',0))} wheel {st.cmd.wheel:.0f}")
