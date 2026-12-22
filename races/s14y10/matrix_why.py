"""S14y10: which change causes the matrix exceptions: hold / stop per recording, s14y9 + one change at a time.
PYTHONPATH=. python races/s14y10/matrix_why.py"""
import csv, glob, sys; sys.path.insert(0, "races/s14y10")
from concurrent.futures import ProcessPoolExecutor
import cv2
from drives import over, pipeline
RE = "+edge.reach_ef=1.4+edge.reach_lat=0.5"; HR = "+edge.hold_reach_ef=1.0+edge.hold_reach_lat=0.2+edge.hold_reach_s=0.4"
C = ["s14y9", "s14y9+det.dash_tail_half=0.12", "s14y9" + RE, "s14y9" + RE + HR, "s14y9+pd.v_min=19", "s14y10"]


def run(a):
    c, rid = a; n, *ov = c.split("+"); d = sorted(glob.glob(f"races/web_*_2026*_{rid}"))[0]
    v = cv2.VideoCapture(d + "/original.mp4"); p = pipeline(n, **over(ov)); o = []
    for r in csv.DictReader(open(d + "/debug.csv")):
        ok, im = v.read()
        if not ok: break
        p.step(im, float(r["time"])); o.append((float(r["time"]), p.edge_track.mode, p.edge_track.turn))
    return o


if __name__ == "__main__":
    ID = ["231738", "094344", "225805"]
    with ProcessPoolExecutor(6) as ex: R = list(ex.map(run, [(c, i) for i in ID for c in C]))
    for k, i in enumerate(ID):
        for j, c in enumerate(C):
            L = R[k * len(C) + j]; q = [n for n, x in enumerate(L) if x[1] == "stop"]; g = []
            for n in q:
                if g and n - g[-1][1] <= 2: g[-1][1] = n
                else: g.append([n, n])
            print(f"{i} {c[:75]:76} hold {sum(x[1] == 'hold' for x in L):4} stop {len(q):4}  " + " ".join(f"f{a}-{b}({L[a][0]:.1f}s,{'R' if L[a][2] > 0 else 'L'})" for a, b in g))
