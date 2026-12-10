"""S14g7: per (scaled) column of a saved frame: bottom level, raw step row, paper V below / floor V above the step."""
import sys
import cv2, numpy as np
sys.path.insert(0, '.')
from app.vision.lane_detector import DetectorConfig

def inter(roi, line, c=None):
    c = c or DetectorConfig.from_yaml()
    sc = 2; h, w = roi.shape[:2]; hs, ws = h // sc, w // sc
    Vs = cv2.resize(cv2.extractChannel(roi, 2), (ws, hs), interpolation=cv2.INTER_AREA).astype(np.float32)
    Ls = cv2.resize(line, (ws, hs), interpolation=cv2.INTER_NEAREST)
    free = cv2.compare(cv2.dilate(Ls, np.ones((5, 3), np.uint8)), 0, cv2.CMP_EQ).astype(np.float32) / 255
    num = cv2.blur(Vs * free, (5, 1), borderType=cv2.BORDER_REPLICATE)
    den = cv2.blur(free, (5, 1), borderType=cv2.BORDER_REPLICATE)
    ok = den > 0.2; okf = ok.astype(np.float32); Vh = num * okf / np.maximum(den, 1e-3)
    k, m = 4, 6
    above = cv2.dilate(Vh, np.ones((k, 1), np.uint8), anchor=(0, k - 1), borderType=cv2.BORDER_CONSTANT, borderValue=0)
    n_above = cv2.boxFilter(okf, -1, (1, k), anchor=(0, k - 1), normalize=False, borderType=cv2.BORDER_CONSTANT)
    pad = np.zeros((m + 1, ws), np.float32)
    s_v = cv2.boxFilter(np.vstack([Vh, pad]), -1, (1, m), anchor=(0, 0), normalize=False, borderType=cv2.BORDER_CONSTANT)[1:hs + 1]
    n_below = cv2.boxFilter(np.vstack([okf, pad]), -1, (1, m), anchor=(0, 0), normalize=False, borderType=cv2.BORDER_CONSTANT)[1:hs + 1]
    cand = ok & (n_above >= 2) & (n_below >= 3) & (above * n_below < 0.75 * s_v)
    cb = cand[::-1]; anyc = cb.any(axis=0); r = np.where(anyc, hs - 1 - cb.argmax(axis=0), -1)
    nb = 6; cnt = okf[-nb:].sum(axis=0); lev = Vh[-nb:].sum(axis=0) / np.maximum(cnt, 1)
    paper = np.full(ws, np.nan); floor = np.full(ws, np.nan)
    for x in np.nonzero(anyc)[0]:
        rr = r[x]; paper[x] = s_v[rr, x] / max(n_below[rr, x], 1)
        a = Vh[max(0, rr - 3):rr + 1, x]; a = a[okf[max(0, rr - 3):rr + 1, x] > 0]
        floor[x] = a.mean() if len(a) else np.nan
    return dict(lev=lev, cnt=cnt, r=r, paper=paper, floor=floor, hs=hs, S=cv2.resize(cv2.extractChannel(roi, 1), (ws, hs), interpolation=cv2.INTER_AREA))

if __name__ == '__main__':
    d = np.load(sys.argv[1])
    for f in sys.argv[2].split(','):
        z = inter(d[f'roi{f}'], d[f'line{f}'])
        print(f'--- f{f} hs {z["hs"]}  p90 lev {np.percentile(z["lev"][z["cnt"]>0], 90):.0f}')
        for x in range(0, len(z['lev']), 15):
            print(f'  x{2*x:4d} lev {z["lev"][x]:5.0f}  step r {z["r"][x]:3d}  paper {z["paper"][x]:5.0f} floor {z["floor"][x]:5.0f}  bottomS {z["S"][-6:, x].mean():4.0f}')
