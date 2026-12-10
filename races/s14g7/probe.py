"""S14g7 probe: per frame, the inputs of _board_edge saved (roi HSV + line mask) for given frames.
python races/s14g7/probe.py RUN CFG F1,F2,... OUT.npz"""
import sys
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, '.')
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start
run, cfg, fr, out = sys.argv[1:5]
want = {int(v) for v in fr.split(',')}
rows = {int(r['frame']): r for r in load_debug(Path(run))}
start = race_start(rows)
pipe = Pipeline(**controller_cfgs(Path(cfg), 'pd')); det = pipe.detector
cur = {}
orig = det._board_edge
def be(roi, line, y0):
    r = orig(roi, line, y0); cur['x'] = (roi.copy(), line.copy(), y0, r.copy()); return r
det._board_edge = be
cap = cv2.VideoCapture(f'{run}/original.mp4'); i = -1; got = {}
while True:
    ok, f = cap.read(); i += 1
    if not ok or i > max(want): break
    r = rows.get(i)
    if r is None or i < start: continue
    cur.clear(); pipe.step(f, float(r['time']))
    if i in want and 'x' in cur:
        roi, line, y0, top = cur['x']
        got[f'roi{i}'] = roi; got[f'line{i}'] = line; got[f'top{i}'] = top; got[f'y0{i}'] = np.array(y0)
np.savez_compressed(out, **got)
print('saved', sorted(k for k in got if k.startswith('top')))
