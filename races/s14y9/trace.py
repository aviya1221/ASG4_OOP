"""S14y9: frame-by-frame replay trace of the lane through a time window (detector, filter, tracker).
PYTHONPATH=. python races/s14y9/trace.py CONFIG_OR_PROFILE DRIVE T0 T1 [--img DIR]"""
import csv, sys
from dataclasses import replace
from pathlib import Path
import cv2, numpy as np
from app.control.pd_image import PDImageConfig
from app.control.selector import SelectorConfig
from app.pipeline import Pipeline
from app.tools.pink_sim import config_path
from app.vision.edge_track import EdgeTrackConfig
from app.vision.lane_detector import DetectorConfig


def replay(cfg, drive, t_end=1e9, det_over=None):
    """Yields (frame index, t, image, pipeline, step result, live row)."""
    cfg = config_path(cfg)
    R = list(csv.DictReader(open(f"races/web_manual_20261213_{drive}/debug.csv")))
    c = cv2.VideoCapture(f"races/web_manual_20261213_{drive}/original.mp4")
    pipe = Pipeline(replace(DetectorConfig.from_yaml(), **DetectorConfig.overrides(cfg)), PDImageConfig.from_yaml(cfg),
                    sel_cfg=SelectorConfig.from_yaml(cfg, "pd"), edge_cfg=EdgeTrackConfig.from_yaml(cfg))
    for i, r in enumerate(R):
        ok, im = c.read()
        t = float(r["time"])
        if not ok or t > t_end:
            break
        yield i, t, im, pipe, pipe.step(im, t), r


def rows3(st, width, f):
    if st is None:
        return None
    w = [max(width * (y - f.dc.vp_y) / (f.dc.near_row - f.dc.vp_y), 1) for y in f.ys]
    return np.round((np.polyval(st.center_poly, f.ys) - f.dc.cam_x) / w, 2)


if __name__ == "__main__":
    cfg, drive, a, b = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
    out = Path(sys.argv[sys.argv.index("--img") + 1]) if "--img" in sys.argv else None
    for i, t, im, p, r, live in replay(cfg, drive, b):
        if t < a:
            continue
        d, f = r.det, p.filter
        print(f"f{i} t {t:6.2f} live {live['et_mode']:5} {live['et_turn']:>5} | det {d.state.fallback_tier if d.state else '-'}"
              f" drop {int(bool(getattr(d, 'guard_dropped', False)))} chain {getattr(p.detector, '_chain_n', 0)}"
              f" pts {len(d.center_pts) if d.center_pts is not None else 0} w {d.width_model[0]/2.47:.2f}"
              f" e {rows3(d.state, d.state.lane_width, f) if d.state else None} | filt {r.track['filt_tier']} rej {f.rejects}"
              f" e {rows3(f.last, f.width, f)} c {f.conf:.2f} | {p.edge_track.mode:5} {p.edge_track.turn:+.0f}")
        if out:
            out.mkdir(parents=True, exist_ok=True)
            v = cv2.resize(im, (640, 360))
            ys = np.arange(215, 359, 3)
            for st, col in ((d.state, (0, 255, 255)), (f.last, (255, 0, 255))):
                if st is not None:
                    q = np.column_stack([np.polyval(st.center_poly, ys), ys])
                    q = q[(abs(q[:, 0]) < 3000)]
                    cv2.polylines(v, [np.int32(q)], False, col, 2)
            for y, x, *_ in (d.center_pts if d.center_pts is not None else []):
                cv2.circle(v, (int(np.clip(x, -5000, 5000)), int(y)), 4, (0, 200, 0), -1)
            cv2.putText(v, f"f{i} t{t:.2f} {p.edge_track.mode}", (5, 20), 0, 0.6, (0, 0, 255), 2)
            cv2.imwrite(str(out / f"f{i:05d}.png"), v[:, :])
