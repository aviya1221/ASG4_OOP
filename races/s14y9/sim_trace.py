"""S14y9: frame-by-frame trace (and images) of one pink sim run.
PYTHONPATH=. python races/s14y9/sim_trace.py CONFIG SEED T0 T1 [--img DIR]"""
import sys
from pathlib import Path
import cv2, numpy as np
from app.pipeline import Pipeline
from app.tools import pink_sim as P

cfg, seed, a, b = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
out = Path(sys.argv[sys.argv.index("--img") + 1]) if "--img" in sys.argv else None
call, n, PIPE = P.Watch.__call__, [0], []
init = Pipeline.__init__


def keep(self, *a, **k):
    init(self, *a, **k); PIPE[:] = [self]


Pipeline.__init__ = keep


def e3(st, w, f):
    return np.round((np.polyval(st.center_poly, f.ys) - f.dc.cam_x) / [max(w * (y - f.dc.vp_y) / (f.dc.near_row - f.dc.vp_y), 1) for y in f.ys], 2)


def step(self, sim, frame, r):
    call(self, sim, frame, r)
    n[0] += 1
    if not a <= sim.t <= b:
        return
    p = PIPE[0]
    f, d = p.filter, r.det
    print(f"{n[0]} t {sim.t:.2f} s {sim.ref.s_prev:.2f} out {100*sim.ref.cte:+.1f} v {100*sim.veh.v:.0f} W {r.cmd.wheel:.0f} V {r.cmd.speed:.0f} | "
          f"det {d.state.fallback_tier if d.state else '-'} {e3(d.state, d.state.lane_width, f) if d.state else None} tail {p.detector._turn_tail is not None}"
          f" | filt {r.track['filt_tier']} {e3(f.last, f.width, f)} c {f.conf:.2f} | {p.edge_track.mode} {p.edge_track.turn:+.0f}")
    if out:
        out.mkdir(parents=True, exist_ok=True)
        v = cv2.resize(frame, (640, 360)); ys = np.arange(215, 359, 3)
        for st, col in ((d.state, (0, 255, 255)), (f.last, (255, 0, 255))):
            if st is not None:
                q = np.column_stack([np.polyval(st.center_poly, ys), ys]); q = q[abs(q[:, 0]) < 3000]
                cv2.polylines(v, [np.int32(q)], False, col, 2)
        for y, x, *_ in d.center_pts if d.center_pts is not None else []:
            cv2.circle(v, (int(np.clip(x, -5000, 5000)), int(y)), 4, (0, 200, 0), -1)
        cv2.putText(v, f"{n[0]} s{sim.ref.s_prev:.2f} {p.edge_track.mode}", (5, 20), 0, 0.6, (0, 0, 255), 2)
        cv2.imwrite(str(out / f"f{n[0]:05d}.png"), v)


P.Watch.__call__ = step
P.run_one((P.config_path(cfg), seed, b + 0.1, "real_pink", True))
