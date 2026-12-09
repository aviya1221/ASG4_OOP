"""S14g: replay vs live per frame in a window. python races/s14g/win.py REPLAY_DIR RUN F0 F1"""
import csv, sys
rd, run, f0, f1 = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
R = {int(r['frame']): r for r in csv.DictReader(open(f'{rd}/replay.csv'))}
L = {int(r['frame']): r for r in csv.DictReader(open(f'races/{run}/debug.csv'))}
print(' f   | live: tier conf  lat    e_far  mode  turn | replay: tier conf  lat   mode  ntr turn  wheel speed e_far')
for f in range(f0, f1 + 1):
    l, r = L.get(f, {}), R.get(f)
    if r is None: continue
    g = lambda d, k: d.get(k, '')
    print(f"{f:5d} | {g(l,'tier'):>3} {float(g(l,'confidence') or 'nan'):5.2f} {float(g(l,'lateral_err') or 'nan'):+6.2f} {float(g(l,'e_far') or 'nan'):+6.2f} {g(l,'et_mode'):>5} {g(l,'et_turn'):>4} |"
          f" {r['tier']:>3} {float(r['confidence']):5.2f} {float(r['lateral_err']):+6.2f} {r['mode']:>5} {r['n_trusted']:>3} {float(r['turn']):+3.0f} {float(r['wheel']):5.0f} {float(r['speed']):5.1f} {float(r['e_far']):+6.2f}")
