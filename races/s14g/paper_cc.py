"""S14g5 prototype: where the board ends. paper_region = per column from the bottom up, the board ends at the first
sustained V drop below drop x the near paper level (ink lines skipped); paper_region_ff = flood-fill variant (leaks).
python races/s14g/paper_cc.py RUN CFG FRAME[,FRAME...] OUTDIR"""
import sys, time
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, '.')
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start
run, cfg, frames, out = sys.argv[1], sys.argv[2], {int(f) for f in sys.argv[3].split(',')}, Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
rows = {int(r['frame']): r for r in load_debug(Path(run))}
start = race_start(rows)
pipe = Pipeline(**controller_cfgs(Path(cfg), 'pd')); det = pipe.detector
info = {}
orig = det._dash_chain
def spy(model):
    ch = orig(model); info['ch'] = ch; return ch
det._dash_chain = spy

def paper_region(hsv, line, drop=0.85, k=4, scale=2):
    """Per column, from the bottom up: paper level = median V of the bottom non-line rows; the board ends at the first
    row where V stays < drop x that level for k rows in a row (ink lines are skipped: a dip, not a step)."""
    V = hsv[..., 2]
    h, w = V.shape
    Vs = cv2.resize(V, (w // scale, h // scale), interpolation=cv2.INTER_AREA).astype(np.float32)
    Ls = cv2.resize(line, (w // scale, h // scale), interpolation=cv2.INTER_NEAREST) > 0
    Ls = cv2.dilate(Ls.astype(np.uint8), np.ones((5, 3), np.uint8)) > 0
    hs, ws = Vs.shape
    Vm = np.where(Ls, np.nan, Vs)
    lev = np.nanmedian(Vm[-6:], axis=0)                       # per column paper level near the car
    glob = np.nanpercentile(Vm[-6:], 90)
    lev = np.where(np.isfinite(lev), lev, glob)
    low = (Vm < drop * lev[None, :])                            # nan (line) -> False: a line never ends the board
    low_f = low[::-1].astype(np.int32)                          # bottom-up
    # run length of consecutive 'low' rows, bottom-up, lines neither extend nor break a run
    run = np.zeros_like(low_f); cur = np.zeros(ws, np.int32)
    isl = Ls[::-1]
    for r in range(hs):
        cur = np.where(isl[r], cur, np.where(low_f[r] > 0, cur + 1, 0)); run[r] = cur
    hit = run >= k
    first = np.where(hit.any(axis=0), hit.argmax(axis=0) - (k - 1), hs)   # bottom-up index where the floor starts
    first = np.maximum(first, 0)
    rr = np.arange(hs)[::-1][:, None]                           # bottom-up index of each row
    reg = rr < first[None, :]
    reg &= np.isfinite(lev)[None, :] & (lev[None, :] >= 0.6 * glob)   # a column whose bottom is not paper: no board
    return cv2.resize(reg.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0

def paper_region_ff(hsv, line, step=0.12, scale=2):
    """Edges = local V steps > step x near paper level, minus ink lines; region = components of non-edge
    pixels that hold the near paper (bottom rows, bright). Half resolution."""
    V = hsv[..., 2]
    h, w = V.shape
    Vs = cv2.resize(V, (w // scale, h // scale), interpolation=cv2.INTER_AREA).astype(np.float32)
    Ls = cv2.resize(line, (w // scale, h // scale), interpolation=cv2.INTER_NEAREST) > 0
    Ls = cv2.dilate(Ls.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    lev = np.percentile(Vs[-6:], 90)
    gx = cv2.Sobel(Vs, cv2.CV_32F, 1, 0, ksize=3) / 8.0
    gy = cv2.Sobel(Vs, cv2.CV_32F, 0, 1, ksize=3) / 8.0
    edge = (np.hypot(gx, gy) > step * lev) & ~Ls
    edge = cv2.dilate(edge.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    free = (~edge).astype(np.uint8)
    n, lab = cv2.connectedComponents(free, connectivity=4)
    seed = (Vs[-4:] >= 0.85 * lev) & (free[-4:] > 0)
    ids = np.unique(lab[-4:][seed]); ids = ids[ids > 0]
    reg = np.isin(lab, ids) | Ls          # lines inside the board count as board
    return cv2.resize(reg.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0

cap = cv2.VideoCapture(f'{run}/original.mp4'); i = -1; times = []
while True:
    ok, fr = cap.read(); i += 1
    if not ok or i > max(frames): break
    r = rows.get(i)
    if r is None or i < start: continue
    info.clear(); pipe.step(fr, float(r['time']))
    if i not in frames or det._roi_hsv is None: continue
    hsv, line = det._roi_hsv, det._line_roi
    t0 = time.perf_counter()
    for _ in range(20): reg = paper_region(hsv, line)
    times.append((time.perf_counter() - t0) / 20 * 1000)
    y0 = int(det.band_idx.min())
    nodes = [(y, x) for y, x in info.get('ch', [])]
    inside = [bool(reg[int(y) - y0, int(x)]) if 0 <= int(y) - y0 < reg.shape[0] and 0 <= int(x) < reg.shape[1] else None for y, x in nodes]
    proc = det.preprocess(fr); img = proc.copy()
    roi = img[y0:y0 + reg.shape[0]]
    roi[~reg] = (roi[~reg] * 0.4 + np.array([0, 0, 160]) * 0.6).astype(np.uint8)   # off-board = red tint
    for (y, x), ins in zip(nodes, inside):
        cv2.circle(img, (int(x), int(y)), 5, (0, 255, 0) if ins else (255, 0, 255), 2)
    cv2.imwrite(str(out / f'pcc_{run[-6:]}_{i}.png'), img)
    print(i, 'board share %.2f' % reg.mean(), 'chain nodes in/out:', sum(1 for v in inside if v), sum(1 for v in inside if v is False), f'{times[-1]:.2f} ms')
