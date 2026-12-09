"""S13t: registered blobs -> (s cm, lateral cm) on board #2's centre line. Lateral + = left of the +s direction
(+s = up the board's left straight, then along the top: clockwise on the reference image)."""
import csv, sys
import numpy as np
W = 'races/s13t/work/'; PX = 970 / 70
C = np.array([[float(r['x']), float(r['y'])] for r in csv.DictReader(open(W + 'centre_px.csv'))])
T = np.roll(C, -1, 0) - np.roll(C, 1, 0); T /= np.hypot(*T.T)[:, None]; N = np.c_[T[:, 1], -T[:, 0]]
def proj(x, y):
    d = np.hypot(C[:, 0] - x, C[:, 1] - y); i = int(np.argmin(d)); return i * 5 / PX, ((np.array([x, y]) - C[i]) @ N[i]) / PX
def load(run):
    out = []
    for r in csv.DictReader(open(W + f'reg_{run}.csv')):
        b = [proj(float(r['x' + j]), float(r['y' + j])) for j in '12' if r.get('x' + j)]
        out.append((float(r['t']), b))
    return out
if __name__ == '__main__':
    for t, b in load(sys.argv[1])[::int(sys.argv[2]) if len(sys.argv) > 2 else 10]:
        print('%5.1f ' % t + '  '.join('s%5.1f l%+5.1f' % q for q in b))
