"""S14g3: per frame, the dash-chain nodes that dash_piece_guard would drop (pieces), with the line they continue.
Runs the pipeline with CFG (guard on, as _s14g2b), and at every chain call also builds the chain with the guard off.
python races/s14g/piece_trace.py RUN CFG F0 F1 [--all]"""
import sys
from pathlib import Path
import cv2
import numpy as np
sys.path.insert(0, '.')
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start
run, cfg, f0, f1 = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
rows = {int(r['frame']): r for r in load_debug(Path(run))}
start = race_start(rows)
pipe = Pipeline(**controller_cfgs(Path(cfg), 'pd'))
det = pipe.detector if hasattr(pipe, 'detector') else pipe.det
c = det.cfg  # frozen: toggled with object.__setattr__
orig_chain = det._dash_chain
info = {}
DUMP = {int(v) for a in sys.argv if a.startswith('--dump=') for v in a[7:].split(',')}
OUT = 'races/s14g/pt'; Path(OUT).mkdir(exist_ok=True)

def chain_labels(ch, cc):
    lab, stats, cents, y0, solid = cc
    out = []
    for y, x in ch:
        m = np.nonzero((np.abs(cents[:, 1] + y0 - y) < 1e-6) & (np.abs(cents[:, 0] - x) < 1e-6))[0]
        if len(m): out.append(int(m[0]))
    return out

def spy(model):
    on = orig_chain(model)
    object.__setattr__(c, "dash_piece_guard", False)
    off = orig_chain(model)
    object.__setattr__(c, "dash_piece_guard", True)
    cc = det._cc
    piece = det._line_pieces(model)
    pf = dict(det._piece_from)
    info.update(model=model, cc=cc, on=chain_labels(on, cc), off=chain_labels(off, cc), piece=piece, pf=pf)
    return on
det._dash_chain = spy
cap = cv2.VideoCapture(f'{run}/original.mp4'); i = -1
while True:
    ok, fr = cap.read(); i += 1
    if not ok or i > f1: break
    r = rows.get(i)
    if r is None or i < start: continue
    info.clear()
    st = pipe.step(fr, float(r['time']))
    if i < f0 or not info: continue
    lab, stats, cents, y0, solid = info['cc']
    a, wy0 = info['model']
    cam = det.cam0.with_width_model(*info['model'])
    dropped = [l for l in info['off'] if info['piece'][l]]
    if not dropped and '--all' not in sys.argv: continue
    if DUMP and i in DUMP:
        proc = det.preprocess(fr); img = proc.copy() if proc.ndim == 3 else cv2.cvtColor(proc, cv2.COLOR_GRAY2BGR)
        roots = set()
        for l in dropped:
            k = l
            while k in info['pf']: k = info['pf'][k]
            roots.add(k)
        for L in range(1, len(stats)):
            col = (255, 128, 0) if L in roots else (0, 0, 255) if L in dropped else (0, 200, 255) if info['piece'][L] else None
            if col is None: continue
            yy, xx = np.nonzero(lab == L); img[yy + y0, xx] = col
        for k, L in enumerate(info['off']):
            cv2.circle(img, (int(cents[L, 0]), int(cents[L, 1] + y0)), 6, (255, 0, 255), 1)
        for k, L in enumerate(info['on']):
            cv2.circle(img, (int(cents[L, 0]), int(cents[L, 1] + y0)), 3, (0, 255, 0), -1)
        cv2.imwrite(f'{OUT}/pt_{Path(run).name[-6:]}_{i}.png', img)
    print(f"{i} off {len(info['off'])} on {len(info['on'])} pieces {int(info['piece'].sum())} dropped {len(dropped)} | et {pipe.edge_track.mode} turn {pipe.edge_track.turn:+.0f}")
    for l in dropped:
        k, path = l, []
        while k in info['pf']:
            k = info['pf'][k]; path.append(k)
        root = k
        bx, by, bw, bh = (int(v) for v in stats[root, :4])
        X, Z = cam.to_ground(np.array([cents[l, 0]]), np.array([cents[l, 1] + y0]))
        # root's pixels: lowest row and x there; its side vs the camera
        py, px = np.nonzero(lab[by:by + bh, bx:bx + bw] == root)
        ybot = py.max() + by + y0; xbot = px[py == py.max()].mean() + bx
        print(f"   piece {l} y{cents[l,1]+y0:.0f} x{cents[l,0]:.0f} px{stats[l,4]} Z{Z[0]:.2f} X{X[0]:+.2f} pos{info['off'].index(l)}/{len(info['off'])}"
              f" <- {len(path)} hops root {root} solid {bool(solid[root])} box y{by+y0}-{by+bh+y0} x{bx}-{bx+bw} bot ({xbot:.0f},{ybot}) cam_x {c.cam_x:.0f} px{stats[root,4]}")
