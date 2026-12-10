"""S14g5: per frame, how many dash components board_edge drops (past the board's edge), and its runtime.
python races/s14g5/edge_count.py RUN CFG OUT.csv [--dump F1,F2,...] [--dumpdir DIR]
Writes frame, dropped, nodes_kept, ms_edge; prints frames with drops (ranges) and timing."""
import argparse, csv, sys, time
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, '.')
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start

ap = argparse.ArgumentParser()
ap.add_argument('run'); ap.add_argument('cfg'); ap.add_argument('out')
ap.add_argument('--dump', default=''); ap.add_argument('--dumpdir', default='races/s14g5/dump')
a = ap.parse_args()
dump = {int(v) for v in a.dump.split(',') if v}
rows = {int(r['frame']): r for r in load_debug(Path(a.run))}
start = race_start(rows)
pipe = Pipeline(**controller_cfgs(Path(a.cfg), 'pd')); det = pipe.detector
tms = []
orig_be = det._board_edge
def be(*args):
    t0 = time.perf_counter(); r = orig_be(*args); tms.append((time.perf_counter() - t0) * 1000); return r
det._board_edge = be
kept = {}
orig_dn = det._dash_nodes
def dn(model):
    nd = orig_dn(model); kept['n'] = len(nd); kept['nd'] = nd; return nd
det._dash_nodes = dn
cap = cv2.VideoCapture(f'{a.run}/original.mp4'); i = -1; res = []
if dump: Path(a.dumpdir).mkdir(parents=True, exist_ok=True)
while True:
    ok, fr = cap.read(); i += 1
    if not ok: break
    r = rows.get(i)
    if r is None or i < start: continue
    kept.clear(); det.edge_dropped = 0
    st = pipe.step(fr, float(r['time']))
    res.append((i, det.edge_dropped, kept.get('n', 0), tms[-1] if tms else 0.0, st.det.ms if st.det is not None else 0.0))
    if i in dump and det._board_top is not None:
        img = det.preprocess(fr).copy()
        top = det._board_top
        for x in range(0, len(top), 2):
            cv2.line(img, (x, int(det.band_idx.min())), (x, int(top[x]) - 1), (0, 0, 160), 1)
        for nd in kept.get('nd', []):
            cv2.circle(img, (int(nd[1]), int(nd[0])), 5, (0, 255, 0), 2)
        cv2.putText(img, f'f{i} drop {det.edge_dropped} mode {pipe.edge_track.mode} turn {pipe.edge_track.turn}',
                    (4, 14), 0, 0.45, (0, 255, 255), 1)
        cv2.imwrite(f'{a.dumpdir}/{Path(a.run).name[-6:]}_f{i:05d}.png', img)
with open(a.out, 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['frame', 'dropped', 'nodes_kept', 'ms_edge', 'ms_det']); w.writerows(res)
fr_d = [x[0] for x in res if x[1] > 0]
rng = []
for fnum in fr_d:
    if rng and fnum - rng[-1][1] <= 2: rng[-1][1] = fnum
    else: rng.append([fnum, fnum])
t = np.array(tms) if tms else np.zeros(1)
dm = np.array([x[4] for x in res])
print(f'{Path(a.run).name}: frames {len(res)}, frames with drops {len(fr_d)}, nodes dropped {sum(x[1] for x in res)}, '
      f'kept {sum(x[2] for x in res)}; edge ms median {np.median(t):.2f} p95 {np.percentile(t, 95):.2f}; detector ms median {np.median(dm):.2f} p95 {np.percentile(dm, 95):.2f}')
print('  ranges:', ' '.join(f'{lo}-{hi}' if hi > lo else f'{lo}' for lo, hi in rng))
