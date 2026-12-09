"""S14g: phone<->rec offset by matching the phone yaw rate (registered track) with the logged wheel.
python races/s14g/offset.py PHONE_RUN REC LO HI"""
import csv, sys
import numpy as np
run, rec, lo, hi = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
R = [r for r in csv.DictReader(open(f'races/s13t/work/reg_{run}.csv')) if r.get('x1')]
t = np.array([float(r['t']) for r in R]); x = np.array([float(r['x1']) for r in R]); y = np.array([float(r['y1']) for r in R])
tg = np.arange(t[0], t[-1], 0.1); xg, yg = np.interp(tg, t, x), np.interp(tg, t, y)
k = np.ones(5) / 5; xg, yg = np.convolve(xg, k, 'same'), np.convolve(yg, k, 'same')
h = np.unwrap(np.arctan2(np.gradient(yg), np.gradient(xg))); yaw = np.gradient(h) / 0.1
T = list(csv.DictReader(open(f'races/{rec}/telemetry.csv')))
tt = np.array([float(r['time']) for r in T]); wh = np.array([float(r['wheel']) for r in T]) - 50
best = []
for off in np.arange(lo, hi, 0.05):
    w = np.interp(tg + off, tt, wh); ok = (tg + off > tt[0]) & (tg + off < tt[-1]) & (np.abs(yaw) < 5)
    if ok.sum() > 100: best.append((abs(np.corrcoef(w[ok], yaw[ok])[0, 1]), off))
best.sort(reverse=True); print('best |corr| / offset:', [(round(c, 3), round(o, 2)) for c, o in best[:5]])
