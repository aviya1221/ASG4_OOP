import sys
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, '.')
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start
run, cfg, fr = sys.argv[1:4]
want = {int(v) for v in fr.split(',')}
rows = {int(r['frame']): r for r in load_debug(Path(run))}
start = race_start(rows)
pipe = Pipeline(**controller_cfgs(Path(cfg), 'pd')); det = pipe.detector
print('guard_board_edge', det.cfg.guard_board_edge, 'paper_guard', det.cfg.paper_guard)
orig = det._centre_on_paper
cur = {}
def cop(d):
    r = orig(d); c = det.cfg
    a, wy0 = d.width_model
    x = np.polyval(d.state.center_poly, det.rows.astype(float))
    hw = np.maximum(c.guard_centre_win * a * (det.rows - wy0), 2.0)
    inside = (x - hw >= 0) & (x + hw <= c.proc_w)
    top = det._board_top
    cur['s'] = (r, np.round(x).astype(int).tolist(), inside.astype(int).tolist(), det.rows.tolist(),
                None if top is None else top[np.clip(x.astype(int), 0, len(top)-1)].tolist())
    return r
det._centre_on_paper = cop
cap = cv2.VideoCapture(f'{run}/original.mp4'); i = -1
while True:
    ok, f = cap.read(); i += 1
    if not ok or i > max(want): break
    r = rows.get(i)
    if r is None or i < start: continue
    cur.clear(); st = pipe.step(f, float(r['time']))
    if i in want: print(i, 'called' if cur else 'not called', cur.get('s'))
