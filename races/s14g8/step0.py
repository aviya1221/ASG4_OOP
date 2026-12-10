"""S14g8 step 0: per frame, the scan runs matched as lines (left / centre / right), centre points, centre poly
and _board_top drawn over the frame; also per matched point: its row vs its column's edge row.
python races/s14g8/step0.py RUN CFG F1,F2,... OUTDIR"""
import sys
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, '.')
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start
run, cfg, fr, out = sys.argv[1:5]
want = {int(v) for v in fr.split(',')}
Path(out).mkdir(parents=True, exist_ok=True)
rows = {int(r['frame']): r for r in load_debug(Path(run))}
start = race_start(rows)
pipe = Pipeline(**controller_cfgs(Path(cfg), 'pd')); det = pipe.detector
cap = cv2.VideoCapture(f'{run}/original.mp4'); i = -1
COL = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
while True:
    ok, f = cap.read(); i += 1
    if not ok or i > max(want): break
    r = rows.get(i)
    if r is None or i < start: continue
    st = pipe.step(f, float(r['time']))
    if i not in want: continue
    d = st.det; top = det._board_top
    img = det.preprocess(f).copy()
    if top is not None:
        for x in range(0, len(top), 2):
            cv2.line(img, (x, int(det.band_idx.min())), (x, int(top[x]) - 1), (0, 0, 160), 1)
        cv2.polyline = None
        pts = np.column_stack([np.arange(len(top)), top]).astype(np.int32)
        cv2.polylines(img, [pts], False, (0, 200, 255), 1)
    msg = []
    if d is not None:
        for y, runs in zip(d.rows, d.runs):
            for x, w, t in runs:
                cv2.line(img, (int(x - w / 2), int(y)), (int(x + w / 2), int(y)), (200, 200, 200), 1)
        for o, p in enumerate(d.line_pts):
            for y, x in p:
                cv2.circle(img, (int(x), int(y)), 3, COL[o], -1)
                if top is not None:
                    e = int(top[int(np.clip(x, 0, len(top) - 1))])
                    msg.append(f'{"LCR"[o]} y{int(y)} x{int(x)} edge{e} past{int(e - y)}')
        if d.state is not None:
            ys = np.arange(int(det.rows.min()), int(det.rows.max()) + 1)
            xs = np.polyval(d.state.center_poly, ys)
            cv2.polylines(img, [np.column_stack([xs, ys]).astype(np.int32)], False, (255, 0, 255), 1)
        for y, x, w in d.center_pts:
            cv2.drawMarker(img, (int(x), int(y)), (255, 0, 255), cv2.MARKER_CROSS, 7, 1)
    tier = d.state.fallback_tier if d is not None and d.state is not None else '-'
    cv2.putText(img, f'f{i} tier {tier} mode {pipe.edge_track.mode}', (4, 14), 0, 0.45, (0, 255, 255), 1)
    big = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
    cv2.imwrite(f'{out}/{Path(run).name[-6:]}_f{i:05d}.png', big)
    print(f'f{i} tier {tier} mode {pipe.edge_track.mode} guard_dropped {d.guard_dropped if d else None}')
    for m in msg: print('   ', m)
