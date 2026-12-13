"""S14y8: why the lane filter drops frames in the bottom-right U: the jump (lane widths) of each of the three rows
(near, mid, far) against the filter's prediction (gate 0.4), real drives vs the sim, s14y7, same stretch of track.
PYTHONPATH=. python races/s14y8/filter_jumps.py [-v]"""
import csv, sys
import cv2, numpy as np
from app.tools import pink_sim as P
from app.control.pd_image import PDImageConfig
from app.control.selector import SelectorConfig
from app.pipeline import Pipeline
from app.vision.edge_track import EdgeTrackConfig
from app.vision.lane_detector import DetectorConfig
from app.vision.lane_filter import LaneFilter
from dataclasses import replace

V = "-v" in sys.argv
LOG = []
orig = LaneFilter.update


def update(self, meas, t):
    st = getattr(meas, "state", meas)
    j = None
    if st is not None and self.x is not None:
        dt = float(np.clip(t - self.t, 1e-3, self.cfg.max_dt))
        j = (np.polyval(st.center_poly, self.ys) - self.x - self.v * dt) / max(self.width, 1.0)
        z = np.polyval(st.center_poly, self.ys) / max(self.width, 1.0)
    w0 = self.width
    out = orig(self, meas, t)
    LOG.append((t, j, None if j is None else z, out.fallback_tier if out else 9, st.fallback_tier if st else 9, st.lane_width if st else 0, w0))
    return out


LaneFilter.update = update


def table(name, rows):
    J = np.array([np.abs(r[1]) for r in rows if r[1] is not None])
    rej = J.max(1) > 0.4
    print(f"{name}: {len(rows)} frames, rejected {rej.sum()} ({100*rej.mean():.0f} %), |jump| near/mid/far median {np.round(np.median(J,0),2)}"
          f" p90 {np.round(np.percentile(J,90,axis=0),2)}; worst row of the rejected near/mid/far {np.bincount(J[rej].argmax(1), minlength=3)}"
          f"; measured / filter lane width median {np.median([r[5]/r[6] for r in rows if r[1] is not None]):.2f}")
    if V:
        for r in rows:
            print(f"   t {r[0]:.2f} det {r[4]} filt {r[3]}", "jump", None if r[1] is None else np.round(r[1], 2), "z", None if r[2] is None else np.round(r[2], 2), f"w {r[5]:.0f}/{r[6]:.0f}")


cfg = P.config_path("s14y7")
for d, a, b in (("131753", 30.0, 31.4), ("131753", 60.1, 61.6), ("131926", 28.7, 30.3)):
    LOG.clear()
    T = [float(r["time"]) for r in csv.DictReader(open(f"races/web_manual_20261213_{d}/debug.csv"))]
    c = cv2.VideoCapture(f"races/web_manual_20261213_{d}/original.mp4")
    pipe = Pipeline(replace(DetectorConfig.from_yaml(), **DetectorConfig.overrides(cfg)), PDImageConfig.from_yaml(cfg),
                    sel_cfg=SelectorConfig.from_yaml(cfg, "pd"), edge_cfg=EdgeTrackConfig.from_yaml(cfg))
    for t in T:
        ok, im = c.read()
        if not ok or t > b:
            break
        pipe.step(im, t)
    table(f"real {d} t {a}-{b}", [r for r in LOG if a <= r[0] <= b])
for seed in (0, 1, 5):
    LOG.clear(); S = []
    call = P.Watch.__call__

    def w(self, sim, frame, r):
        call(self, sim, frame, r); S.append((float(sim.ref.s_prev), len(self.laps)))
    P.Watch.__call__ = w
    P.run_one((cfg, seed, 24.0, "real_pink", True))
    P.Watch.__call__ = call
    table(f"sim seed {seed} s 2.14-2.34", [l for l, (s, n) in zip(LOG, S) if 2.14 <= s <= 2.34 and n == 0])
