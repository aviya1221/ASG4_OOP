"""S14y10: what the two hold rules do on every recording: frames where rule 1 let a refused dash start a chain, reads rule 2 blocked,
and each stretch where the wheel or the held side differs from the replay without them, with the side the lane really took afterwards
(median far centre of the next 1 s of pass frames). A lengthened hold or a blocked side change in an S would show here.
PYTHONPATH=. .venv/Scripts/python.exe races/s14y10/hold_rules.py [ID ...]"""
import csv, glob, sys; sys.path.insert(0, "races/s14y10")
from concurrent.futures import ProcessPoolExecutor
import cv2, numpy as np
from drives import pipeline
OFF = dict(det=dict(hold_start_votes=0), edge=dict(hold_width_ratio=0.0))
IDS = ["111534", "104548", "134620", "135125", "135457", "131753", "164301", "152920", "225643", "225805", "175621", "093559", "095802", "233935", "204940",
       "094344", "231738", "172838", "174552", "212528", "235216", "113432"]


def folder(i):
    for q in (f"races/web_*_2026*_{i}", f"races/s14y6/*_{i}/lap", f"races/newcar/*_{i}/lap*"):
        g = sorted(glob.glob(q))
        if g: return g[0]


def run(a):
    rid, on = a; cv2.setNumThreads(1)
    d = folder(rid); v = cv2.VideoCapture(d + "/original.mp4"); p = pipeline("s14y10", **({} if on else OFF)); D, E = p.detector, p.edge_track; f = {}; out = []
    if on:
        hs, br = D._hold_starts, E._beyond_reach
        def starts(*x):
            r = hs(*x); f["r1"] = bool(r.any()); return r
        def beyond(st, w, t=None):
            r = br(st, w, t)
            f["r2"] = r and E.stable_width and E.mode == "hold" and st.lateral_err * E.turn <= -.8 and w > 1.33 * E.stable_width; return r
        D._hold_starts, E._beyond_reach = starts, beyond
    rows = list(csv.DictReader(open(d + "/debug.csv"))); s0 = min([i for i, r in enumerate(rows) if r.get("tier")] or [0])
    for i, r in enumerate(rows):
        ok, im = v.read()
        if not ok: break
        if i < s0: continue
        f.clear(); q = p.step(im, float(r["time"]))
        out.append((i, float(r["time"]), E.mode, E.turn, q.cmd.wheel, q.cmd.e_far, bool(f.get("r1")), bool(f.get("r2"))))
    return out


if __name__ == "__main__":
    I = sys.argv[1:] or IDS
    with ProcessPoolExecutor(7) as ex: R = list(ex.map(run, [(i, o) for i in I for o in (1, 0)]))
    L = {"pass": "p", "hold": "h", "stop": "s", "grace": "g", "track": "t"}; ch = lambda x: L[x[2]].upper() if x[3] > 0 else L[x[2]]
    def longest(X):
        b = k = 0.0
        for a, c in zip(X, X[1:]): k = k + c[1] - a[1] if a[2] == "hold" else 0.0; b = max(b, k)
        return b
    for k, rid in enumerate(I):
        A, B = R[2 * k], R[2 * k + 1]; n = min(len(A), len(B)); c = lambda X, m: sum(x[2] == m for x in X)
        ix = np.array([i for i in range(n) if A[i][2:4] != B[i][2:4] or abs(A[i][4] - B[i][4]) > 20])
        print(f"{rid}: {n} frames | rule 1 let in {sum(a[6] for a in A)}, rule 2 blocked {sum(a[7] for a in A)} | hold {c(B, 'hold')} -> {c(A, 'hold')}, stop {c(B, 'stop')} -> {c(A, 'stop')}, "
              f"longest hold {longest(B):.2f} -> {longest(A):.2f} s | frames that differ {len(ix)}")
        if not len(ix): continue
        for g in np.split(ix, np.nonzero(np.diff(ix) > 8)[0] + 1):
            a, b = g[0], g[-1]; aft = [np.median(z) if len(z := [X[i][5] for i in range(b + 1, min(b + 30, n)) if X[i][2] == "pass"]) else float("nan") for X in (B, A)]
            nh = [c(X[a:b + 1], "hold") for X in (B, A)]
            print(f"   f{A[a][0]}-{A[b][0]} {A[a][1]:.2f}-{A[b][1]:.2f} s hold {nh[0]}->{nh[1]} | off {''.join(map(ch, B[a:b + 1]))[:70]} wheel {np.median([B[i][4] for i in g]):.0f} | on {''.join(map(ch, A[a:b + 1]))[:70]} wheel {np.median([A[i][4] for i in g]):.0f}"
                  f" | r1 {sum(A[i][6] for i in range(a, b + 1))} r2 {sum(A[i][7] for i in range(a, b + 1))} | far centre after {aft[0]:+.1f} / {aft[1]:+.1f}")
