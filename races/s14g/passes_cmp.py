"""S14g: per pass through bend X (s 240->185) and Y (s 135->75), dir. 2, phone truth + car log, for a run.
python races/s14g/passes_cmp.py PHONE_RUN REC OFFSET"""
import csv, sys
import numpy as np
sys.path.insert(0, 'races/s13t'); from proj2 import load
run, rec, off = sys.argv[1], sys.argv[2], float(sys.argv[3])
P = [(t, b[0]) for t, b in load(run) if b]
D = list(csv.DictReader(open(f'races/{rec}/debug.csv'))); T = list(csv.DictReader(open(f'races/{rec}/telemetry.csv')))
DT = np.array([float(r['time']) for r in D])
for name, s_hi, s_lo in (('X', 240, 185), ('Y', 135, 75)):
    # passes: runs of fixes inside the window, split when time gap > 2 s
    ins = [(t, s, l) for t, (s, l) in P if s_lo <= s <= s_hi]
    passes, cur = [], []
    for p in ins:
        if cur and p[0] - cur[-1][0] > 2.0: passes.append(cur); cur = []
        cur.append(p)
    if cur: passes.append(cur)
    for ps in passes:
        if len(ps) < 5: continue
        t0, t1 = ps[0][0], ps[-1][0]
        lm = max(ps, key=lambda p: p[2])
        i0, i1 = int(np.argmin(abs(DT - (t0 + off)))), int(np.argmin(abs(DT - (t1 + off))))
        modes = [D[i]['et_mode'] for i in range(i0, i1 + 1)]
        wh_r = sum(1 for i in range(i0, i1 + 1) if float(T[i]['wheel'] or 50) >= 60)
        sp = [float(T[i]['speed']) for i in range(i0, i1 + 1) if T[i]['speed']]
        turns = {D[i]['et_turn'] for i in range(i0, i1 + 1) if D[i]['et_mode'] == 'hold'}
        print(f"{name} phone {t0:5.1f}-{t1:5.1f} ({t1-t0:3.1f} s) max lat {lm[2]:+5.1f} at s {lm[1]:4.0f} | "
              f">5cm {sum(p[2] > 5 for p in ps):2d}/{len(ps)} | hold {modes.count('hold')/len(modes):4.0%} hold sides {sorted(turns)} "
              f"wheel>=60 {wh_r:2d} fr | speed mean {np.mean(sp):4.1f}")
