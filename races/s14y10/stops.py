"""S14y10: where a config's stop / hold frames lie: on the board (|lat| < 8 cm, car driving live) or not.
PYTHONPATH=. python races/s14y10/stops.py CONFIG ..."""
import csv, sys; sys.path.insert(0, "races/s14y10")
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from drives import D
from score import run, truth
if __name__ == "__main__":
    C = sys.argv[1:]; DR = ["1", "2", "3"]; T = {d: truth(d) for d in DR}
    SP = {d: np.array([float(r["speed"] or 0) for r in csv.DictReader(open(f"{D[d]}/telemetry.csv"))]) for d in DR}
    with ProcessPoolExecutor(6) as ex: R = list(ex.map(run, [(c, d) for c in C for d in DR]))
    for i, c in enumerate(C):
        for j, d in enumerate(DR):
            L = R[i * 3 + j]; n = min(len(L), len(SP[d])); m = np.array([x[1] for x in L[:n]]); t = np.array([x[0] for x in L[:n]]); s, lat = T[d][1][:n], T[d][2][:n]
            on = (np.abs(lat) < .08) & (SP[d][:n] > 1)
            q = np.nonzero((m == "stop") & on)[0]; seg = [(round(float(t[a[0]]), 1), round(float(t[a[-1]]), 1), round(float(s[a[0]]), 2)) for a in np.split(q, np.nonzero(np.diff(q) > 2)[0] + 1) if len(a)]
            print(f"{c:40} {d} driving on board {on.sum()}: pass {(on & (m == 'pass')).sum()} hold {(on & (m == 'hold')).sum()} stop {len(q)}  off/standing stop {((m == 'stop') & ~on).sum()}  stops (t0, t1, s) {seg}")
