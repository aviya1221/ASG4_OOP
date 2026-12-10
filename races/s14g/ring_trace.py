"""S14g4: per frame, each dash-chain node's surroundings: share of warm (floor-coloured, guard_warm) pixels and
mean V relative to the near paper level, in a ring around the dash's bbox (line pixels left out).
python races/s14g/ring_trace.py RUN CFG F0 F1 [--summary]"""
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
det = pipe.detector
c = det.cfg
orig = det._dash_chain
info = {}
def spy(model):
    ch = orig(model)
    info['ch'], info['cc'] = ch, det._cc
    return ch
det._dash_chain = spy
PAD = 6
summ = []
cap = cv2.VideoCapture(f'{run}/original.mp4'); i = -1
while True:
    ok, fr = cap.read(); i += 1
    if not ok or i > f1: break
    r = rows.get(i)
    if r is None or i < start: continue
    info.clear()
    st = pipe.step(fr, float(r['time']))
    if i < f0 or not info.get('ch'): continue
    lab, stats, cents, y0, solid = info['cc']
    hsv = det._roi_hsv
    if hsv is None: continue
    h_lo, h_hi, s_min = c.guard_warm
    warm = cv2.inRange(hsv, np.array([h_lo, s_min, 0], np.uint8), np.array([h_hi, 255, 255], np.uint8)) > 0
    line = lab > 0
    V = hsv[..., 2].astype(float)
    nearV = np.percentile(V[-20:][~line[-20:]], 90)
    nb = hsv[-20:][~line[-20:] & (V[-20:] >= 0.85 * nearV)]
    def hmed(px):   # circular median-ish hue (OpenCV 0-179) via mean angle, and median S
        a = px[:, 0].astype(float) * np.pi / 90.0
        return (np.degrees(np.arctan2(np.sin(a).mean(), np.cos(a).mean())) / 2.0) % 180, float(np.median(px[:, 1]))
    pH, pS = hmed(nb) if len(nb) else (np.nan, np.nan)
    out = []
    for y, x in info['ch']:
        m = np.nonzero((np.abs(cents[:, 1] + y0 - y) < 1e-6) & (np.abs(cents[:, 0] - x) < 1e-6))[0]
        if not len(m): continue
        L = int(m[0]); bx, by, bw, bh = (int(v) for v in stats[L, :4])
        ya, yb, xa, xb = max(by - PAD, 0), min(by + bh + PAD, lab.shape[0]), max(bx - PAD, 0), min(bx + bw + PAD, lab.shape[1])
        ring = ~line[ya:yb, xa:xb]
        ws = warm[ya:yb, xa:xb][ring].mean() if ring.any() else np.nan
        vr = V[ya:yb, xa:xb][ring].mean() / max(nearV, 1) if ring.any() else np.nan
        rp = hsv[ya:yb, xa:xb][ring]
        rH, rS = hmed(rp) if len(rp) else (np.nan, np.nan)
        dH = abs((rH - pH + 90) % 180 - 90)
        out.append((y, x, ws, vr, dH, rS, pS))
        summ.append((i, y, ws, vr))
    if '--summary' not in sys.argv:
        print(i, f"et {pipe.edge_track.mode} turn {pipe.edge_track.turn:+.0f} warm_paper {det._paper_ref}", f"pH {pH:.0f} pS {pS:.0f}", ' '.join(f"({y:.0f},{x:.0f} w{ws:.2f} v{vr:.2f} dH{dH:.0f} rS{rS:.0f})" for y, x, ws, vr, dH, rS, _p in out))
if '--summary' in sys.argv:
    a = np.array([s[2] for s in summ]); v = np.array([s[3] for s in summ])
    print(run[-6:], 'nodes', len(a), 'warm share >= .3/.5/.7:', (a >= .3).sum(), (a >= .5).sum(), (a >= .7).sum(),
          '| v < .8/.7:', (v < .8).sum(), (v < .7).sum(), '| paper_ref', det._paper_ref)
    bad = [s for s in summ if s[2] >= .5]
    print('  frames warm>=.5:', sorted({s[0] for s in bad})[:60])
