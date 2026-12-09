"""S13t: compare passes of one bend at the same track points (s), phone truth + the car's own log.
python races/s13t/passes.py RUN REC OFFSET S_FROM S_TO PASS_T0,PASS_T1 [PASS_T0,PASS_T1 ...]
OFFSET = rec time - phone time. Each pass = a phone time window; rows every 3 cm of s in driving order."""
import csv, sys
import numpy as np
sys.path.insert(0, 'races/s13t'); from proj2 import load
run, rec, off, s0, s1 = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
P = [(t, b[0]) for t, b in load(run) if b]
D = list(csv.DictReader(open(f'races/{rec}/debug.csv'))); Tl = list(csv.DictReader(open(f'races/{rec}/telemetry.csv')))
DT = np.array([float(r['time']) for r in D])
f = lambda x: float(x) if x not in ('', None) else float('nan')
step = 3 if s1 > s0 else -3
for w in sys.argv[6:]:
    a, b = map(float, w.split(','))
    pts = [(t, s, l) for t, (s, l) in P if a <= t <= b]
    print(f'\n== pass phone {a:.1f}-{b:.1f} s (rec {a+off:.1f}-{b+off:.1f})')
    print('   s  | t_ph  lat_ph | tier conf  vis  lat_err head_err e_far  k_mid | et_mode  wheel speed')
    for sq in np.arange(s0, s1, step):
        c = [p for p in pts if abs(p[1] - sq) < 2.0]
        if not c: print(f'{sq:5.0f} | (no phone fix)'); continue
        t, s, l = min(c, key=lambda p: abs(p[1] - sq)); i = int(np.argmin(abs(DT - (t + off)))); r = D[i]
        print(f"{sq:5.0f} | {t:5.1f} {l:+6.1f} | {r['tier']:>3} {f(r['confidence']):5.2f} {r['vis_left']}{r['vis_centre']}{r['vis_right']:>1} {f(r['lateral_err']):+7.3f} {f(r['heading_err']):+7.3f} {f(r['e_far']):+6.3f} {f(r['kappa_mid']):+6.2f} | {r['et_mode']:>6} {f(Tl[i]['wheel']):5.0f} {f(Tl[i]['speed']):5.1f}")
