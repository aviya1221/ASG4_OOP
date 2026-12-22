"""S14y10: do the reach guards block a REAL change of side (S bends)? Every white recording replayed with the guards on and off:
each stretch where the held side / mode differs, and the side the lane really took = the next 1 s of pass frames (either run).
PYTHONPATH=. python races/s14y10/s_reversal.py [--img DIR]"""
import csv, glob, sys; sys.path.insert(0, "races/s14y10")
from concurrent.futures import ProcessPoolExecutor
import cv2, numpy as np
from drives import pipeline
IDS = ["225643", "225805", "175621", "093559", "095802", "233935", "164301", "152920", "204940", "094344", "231738", "172838", "174552", "212528", "235216", "113432"]
OFF = dict(reach_ef=0.0, hold_reach_ef=0.0)


def run(a):
    rid, off = a
    d = sorted(glob.glob(f"races/web_*_2026*_{rid}"))[0]; c = cv2.VideoCapture(d + "/original.mp4"); p = pipeline("s14y10", edge=OFF if off else {}); out = []
    for i, r in enumerate(csv.DictReader(open(d + "/debug.csv"))):
        ok, im = c.read()
        if not ok: break
        q = p.step(im, float(r["time"])); e = p.edge_track
        out.append((float(r["time"]), e.mode, e.turn, q.cmd.wheel, q.cmd.e_far, bool(e.out_of_reach), float(r["e_far"] or 0) if r.get("e_far") else 0.0))
    return out


if __name__ == "__main__":
    with ProcessPoolExecutor(6) as ex: R = list(ex.map(run, [(i, o) for i in IDS for o in (0, 1)]))
    for k, rid in enumerate(IDS):
        A, B = R[2 * k], R[2 * k + 1]; n = min(len(A), len(B))
        df = np.array([abs(A[i][3] - B[i][3]) > 20 for i in range(n)]); ix = np.nonzero(df)[0]
        fl = lambda X: sum(X[i][2] != X[i - 1][2] for i in range(1, n))
        print(f"{rid}: {n} frames, guard dropped a read on {sum(a[5] for a in A)}, wheel differs > 20 on {len(ix)}; side changes on/off {fl(A)}/{fl(B)}; stop on/off {sum(a[1] == 'stop' for a in A[:n])}/{sum(b[1] == 'stop' for b in B[:n])}")
        if not len(ix): continue
        for g in np.split(ix, np.nonzero(np.diff(ix) > 8)[0] + 1):
            a, b = g[0], g[-1]
            nx = [np.sign(X[i][4]) for X in (A, B) for i in range(b + 1, min(b + 30, n)) if X[i][1] == "pass" and abs(X[i][4]) > .3]
            s = lambda X: "".join({"pass": "p", "hold": "h", "stop": "s", "grace": "g", "track": "t"}[X[i][1]] if X[i][2] <= 0 else {"pass": "P", "hold": "H", "stop": "S", "grace": "G", "track": "T"}[X[i][1]] for i in range(a, b + 1))[:60]
            print(f"   f{a}-{b} {A[a][0]:.2f}-{A[b][0]:.2f} s | on {s(A)} wheel {np.median([A[i][3] for i in g]):.0f} | off {s(B)} wheel {np.median([B[i][3] for i in g]):.0f} | lane afterwards {np.mean(nx) if nx else float('nan'):+.1f} (n {len(nx)})")
