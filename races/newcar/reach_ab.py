"""S14y12: the U-turn exits of a lap, same frames, with and without the reach guards (open loop).
PYTHONPATH=. python races/newcar/reach_ab.py LAP_DIR f0-f1 [...]"""
import csv, sys, cv2; sys.path.insert(0, "races/s14y10")
from drives import pipeline
b, W = sys.argv[1], [tuple(map(int, a.split("-"))) for a in sys.argv[2:]]
OFF = dict(reach_ef=0.0, hold_reach_ef=0.0)
V = {"guards": {}, "no guards": OFF, "no hold guard": dict(hold_reach_ef=0.0)}; R = {}
D = list(csv.DictReader(open(b + "/debug.csv")))
for n, e in V.items():
    p = pipeline("s14y10", edge=e); c = cv2.VideoCapture(b + "/original.mp4"); R[n] = []
    for i, r in enumerate(D[:W[-1][1] + 1]):
        q = p.step(c.read()[1], float(r["time"])); k = q.track or {}
        R[n].append((p.edge_track.mode, p.edge_track.turn, q.cmd.wheel, bool(p.edge_track.out_of_reach), k))
print("track keys", list(R["guards"][W[0][0]][4]))
f = lambda x: "" if x in (None, "") else f"{float(x):+.1f}"
for lo, hi in W:
    print("=====", lo, hi)
    for i in range(lo, hi, 2):
        k = R["guards"][i][4]
        print(f"f{i} live {D[i]['et_mode']:5s} {float(D[i]['et_turn'] or 0):+.0f} | read lat {f(D[i]['lateral_err'])} e_far {f(D[i]['e_far'])} filt {k.get('filt_tier')} | " +
              " | ".join(f"{n}: {m[0]:5s} {m[1]:+.0f} w{m[2]:3.0f}{' BLOCKED' if m[3] else ''}" for n, m in ((n, R[n][i]) for n in V)))
