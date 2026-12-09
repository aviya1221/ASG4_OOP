"""S14g: phone track (s, lat cm on board #2) + car log per step. python races/s14g/track.py PHONE_RUN REC OFFSET [STEP]"""
import csv, sys
import numpy as np
sys.path.insert(0, 'races/s13t'); from proj2 import load
run, rec, off = sys.argv[1], sys.argv[2], float(sys.argv[3]); st = int(sys.argv[4]) if len(sys.argv) > 4 else 2
P = load(run)
D = list(csv.DictReader(open(f'races/{rec}/debug.csv'))); T = list(csv.DictReader(open(f'races/{rec}/telemetry.csv')))
DT = np.array([float(r['time']) for r in D])
f = lambda v: float(v) if v not in ('', None) else float('nan')
for t, b in P[::st]:
    i = int(np.argmin(abs(DT - (t + off)))); r = D[i]
    pos = '  '.join(f's{s:5.0f} l{l:+5.1f}' for s, l in b) or '(no fix)'
    print(f"{t:5.1f} f{i:4d} | {pos:28s} | t{r['tier']:>1} {r['et_mode']:>5} turn {f(r['et_turn']):+.0f} ef {f(r['e_far']):+5.2f} wh {f(T[i]['wheel']):4.0f} sp {f(T[i]['speed']):4.1f}")
