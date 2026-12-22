"""S14y10: the U2 passes replayed N times with small disturbances (image noise, brightness +-3 %, 3 % dropped frames, start moved up to
1 s), since a plain replay does not reproduce every live flip (drive 1 at 46.36 s). Counts passes with a wrong-side run >= 3 / >= 8 frames.
PYTHONPATH=. python races/s14y10/jitter.py [--n 12] CONFIG[+key=v] ..."""
import sys; sys.path.insert(0, "races/s14y10")
from concurrent.futures import ProcessPoolExecutor
import cv2, numpy as np
from drives import D, live, over, pipeline
from score import truth as _truth
from functools import lru_cache
truth = lru_cache(_truth)
W = [("1", 14, 19), ("1", 42, 47.2), ("2", 19.5, 25.5), ("2", 52, 58), ("3", 32, 38.6), ("3", 78, 85.2), ("131753", 28, 31.7), ("131753", 58, 61.9)]


def run(a):
    cfg, (d, t0, t1), k = a
    rng = np.random.default_rng(1000 * k + int(t0)); name, *ov = cfg.split("+")
    p = pipeline(name, **over(ov)); g = truth(d)[0]; c = cv2.VideoCapture(f"{D[d]}/original.mp4")
    L = live(d); i0 = next(i for i, r in enumerate(L) if float(r['time']) >= t0); c.set(cv2.CAP_PROP_POS_FRAMES, i0)
    t0 += rng.uniform(0, 1); b = rng.uniform(.97, 1.03); best = runs = n = 0
    for i, r in enumerate(L[i0:], i0):
        t = float(r["time"])
        if t > t1: break
        if not c.grab(): break
        if t < t0 or rng.random() < .03: continue
        im = c.retrieve()[1]; z = np.empty(im.shape, np.int16); cv2.randn(z, 0, 3)
        w = p.step(np.clip(im * b + z, 0, 255).astype(np.uint8), t).cmd.wheel
        bad = g[i] != 0 and (w - 50) * g[i] < -15
        n += bad; runs = runs + 1 if bad else 0; best = max(best, runs)
    return best, n


if __name__ == "__main__":
    A = sys.argv[1:]; N = int(A.pop(A.index("--n") + 1)) if "--n" in A else 12; C = [a for a in A if a != "--n"]
    J = [(c, w, k) for c in C for w in W for k in range(N)]
    with ProcessPoolExecutor(6) as ex: R = np.array(list(ex.map(run, J, chunksize=2))).reshape(len(C), len(W), N, 2)
    print(f"{N} disturbed replays per pass: passes with a wrong-side run >= 3 / >= 8 frames, mean wrong frames\n" + " " * 44 + "  ".join(f"{d[:3]}@{a:<9}" for d, a, _ in W) + "  ALL")
    for c, r in zip(C, R):
        f = lambda q: f"{(q[..., 0] >= 3).sum():2}/{(q[..., 0] >= 8).sum():2} {q[..., 1].mean():4.1f}"
        print(f"{c:42}  " + "    ".join(f(q) for q in r) + f"   {(r[..., 0] >= 3).sum()}/{(r[..., 0] >= 8).sum()} of {r[..., 0].size}, {r[..., 1].mean():.1f}")
