"""S14y10: replay of the three car drives of 2026-12-14 (and the older pink drives) with any config.
PYTHONPATH=. python races/s14y10/drives.py CONFIG DRIVE T0 T1 [--img DIR] [--set det.key=v ...]   (DRIVE: 1 2 3 or 131753)"""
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

D = {"1": "races/s14y6/20261214_134620/lap", "2": "races/s14y6/20261214_135125/lap",
     "3": "races/s14y6/20261214_135457/lap", "131753": "races/web_manual_20261213_131753"}


def live(drive):
    return list(csv.DictReader(open(f"{D[drive]}/debug.csv")))


def pipeline(cfg, det={}, edge={}, pd={}):
    cfg = config_path(cfg)
    return Pipeline(replace(DetectorConfig.from_yaml(), **{**DetectorConfig.overrides(cfg), **det}),
                    replace(PDImageConfig.from_yaml(cfg), **pd), sel_cfg=SelectorConfig.from_yaml(cfg, "pd"),
                    edge_cfg=replace(EdgeTrackConfig.from_yaml(cfg), **edge))


def replay(cfg, drive, t_end=1e9, t0=-1e9, det={}, edge={}, pd={}):
    """Yields (frame, t, image, pipeline, result, live row); frames before t0 are skipped (cold start)."""
    c = cv2.VideoCapture(f"{D[drive]}/original.mp4")
    p = pipeline(cfg, det, edge, pd)
    for i, r in enumerate(live(drive)):
        ok, im = c.read()
        t = float(r["time"])
        if not ok or t > t_end:
            break
        if t >= t0:
            yield i, t, im, p, p.step(im, t), r


def rows3(st, width, f):
    if st is None:
        return "-"
    w = [max(width * (y - f.dc.vp_y) / (f.dc.near_row - f.dc.vp_y), 1) for y in f.ys]
    return " ".join(f"{v:+.1f}" for v in (np.polyval(st.center_poly, f.ys) - f.dc.cam_x) / w)


def over(args):
    o = {"det": {}, "edge": {}, "pd": {}}
    for a in args:
        k, v = a.split("=")
        s, k = k.split(".")
        o[s][k] = {"true": True, "false": False}.get(v, None) if v in ("true", "false") else float(v)
    return o


if __name__ == "__main__":
    cfg, drive, a, b = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
    out = Path(sys.argv[sys.argv.index("--img") + 1]) if "--img" in sys.argv else None
    o = over(sys.argv[sys.argv.index("--set") + 1:]) if "--set" in sys.argv else {}
    for i, t, im, p, r, lv in replay(cfg, drive, b, **o):
        if t < a:
            continue
        d, f, e = r.det, p.filter, p.edge_track
        print(f"f{i} {t:6.2f} LIVE {lv['et_mode']:5}{float(lv['et_turn'] or 0):+.0f} w{float(lv.get('wheel') or lv.get('wheel_cmd') or -1):3.0f} |"
              f" det {d.state.fallback_tier if d.state else '-'} n{len(d.center_pts) if d.center_pts is not None else 0}"
              f" L{len(d.line_pts[0])} R{len(d.line_pts[2])} e {rows3(d.state, d.state.lane_width if d.state else 1, f)} |"
              f" filt {r.track['filt_tier']} e {rows3(f.last, f.width, f)} c {f.conf:.2f} | {e.mode:5}{e.turn:+.0f} w{r.cmd.wheel:3.0f}")
        if out:
            out.mkdir(parents=True, exist_ok=True)
            v = cv2.resize(im, (640, 360))
            ys = np.arange(215, 359, 3)
            for st, col in ((d.state, (0, 255, 255)), (f.last, (255, 0, 255))):
                if st is not None:
                    q = np.column_stack([np.polyval(st.center_poly, ys), ys])
                    cv2.polylines(v, [np.int32(q[abs(q[:, 0]) < 3000])], False, col, 2)
            for y, x, *_ in (d.center_pts if d.center_pts is not None else []):
                cv2.circle(v, (int(np.clip(x, -5000, 5000)), int(y)), 4, (0, 200, 0), -1)
            for k, col in ((0, (255, 100, 0)), (2, (0, 100, 255))):
                for y, x, *_ in d.line_pts[k]:
                    cv2.circle(v, (int(np.clip(x, -5000, 5000)), int(y)), 3, col, -1)
            cv2.putText(v, f"f{i} t{t:.2f} {e.mode} {e.turn:+.0f}", (5, 20), 0, 0.6, (0, 0, 255), 2)
            cv2.imwrite(str(out / f"f{i:05d}.png"), v)
