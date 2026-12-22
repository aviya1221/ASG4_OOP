"""S14y10: the long wrong-side runs (>= 6 frames) of jitter.py's disturbed replays: when, in which mode, and the reads before.
PYTHONPATH=. python races/s14y10/jitter_why.py CONFIG N [--img DIR]"""
import sys; sys.path.insert(0, "races/s14y10")
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import cv2, numpy as np
from drives import D, live, over, pipeline
from jitter import W, truth


def run(a):
    cfg, (d, t0, t1), k = a
    rng = np.random.default_rng(1000 * k + int(t0)); name, *ov = cfg.split("+")
    p = pipeline(name, **over(ov)); g = truth(d)[0]; c = cv2.VideoCapture(f"{D[d]}/original.mp4")
    L = live(d); i0 = next(i for i, r in enumerate(L) if float(r["time"]) >= t0); c.set(cv2.CAP_PROP_POS_FRAMES, i0)
    t0 += rng.uniform(0, 1); b = rng.uniform(.97, 1.03); H, out, n = [], [], 0
    for i, r in enumerate(L[i0:], i0):
        t = float(r["time"])
        if t > t1 or not c.grab(): break
        if t < t0 or rng.random() < .03: continue
        im = c.retrieve()[1]; z = np.empty(im.shape, np.int16); cv2.randn(z, 0, 3)
        q = p.step(np.clip(im * b + z, 0, 255).astype(np.uint8), t); f, e = p.filter, p.edge_track
        ef = lambda st, w: (st.center_x(p.detector.cfg.far_row) - 320) / max(w * e._far_scale(), 1) if st is not None else np.nan
        ds = q.det.state; tl = p.detector._turn_tail
        H.append(f"{t:.2f}{'*' if g[i] and (q.cmd.wheel - 50) * g[i] < -15 else ' '}{e.mode[0]}{e.turn:+.0f}{'F' if e.flipped else ' '} det {ds.fallback_tier if ds else '-'} {ds.lateral_err if ds else 9:+.1f}/{ef(ds, ds.lane_width) if ds else 9:+.1f} n{getattr(p.detector, '_chain_n', 0) if q.det.center_pts is not None else 0} tail {f'{tl[2]:+.0f}x{tl[3]}' if tl else '  - '} filt {q.track['filt_tier']} {ef(f.last, f.width):+.1f} c{f.conf:.2f}")
        n = n + 1 if "*" in H[-1][:8] else 0
        if n == 6: out.append((k, d, i, H[-18:]))
    return out


if __name__ == "__main__":
    J = [(sys.argv[1], w, k) for w in W for k in range(int(sys.argv[2]))]
    with ProcessPoolExecutor(6) as ex: R = list(ex.map(run, J))
    for o in R:
        for k, d, i, H in o:
            print(f"--- seed {k} drive {d} frame {i}"); print("\n".join("   " + h for h in H))
