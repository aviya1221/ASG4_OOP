"""S14y2 gradient: per-row guard stats on chosen frames of a clip (detector + filter as eval_paper).
Per judged row of the centre window: paper share (band level, with warm), brightness share (band level),
brightness share with the lateral level, window V median / band level / lateral level, window S / H median,
warm share. Also writes a dump png per frame.
usage: python races/s14y2/grad/rowstats.py <video> <frames a,b,c> <outdir> key=value ..."""
import sys
from dataclasses import replace
from pathlib import Path
import cv2
import numpy as np
import yaml
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from app.vision.lane_detector import DetectorConfig, LaneDetector
from app.vision.lane_filter import LaneFilter

video, frames, out = Path(sys.argv[1]), {int(v) for v in sys.argv[2].split(",")}, Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
ov = {k: yaml.safe_load(v) for k, v in (s.split("=", 1) for s in sys.argv[4:])}
cfg = replace(DetectorConfig.from_yaml(), **ov)
lat = cfg.guard_lat_win or 0.5
det, filt = LaneDetector(cfg), LaneFilter(cfg)
det_lat = LaneDetector(replace(cfg, guard_lat_win=lat))
c = det.cfg
st = {}
orig_pb, orig_cop = det._paper_bands, det._centre_on_paper


def pb(hsv, line):
    st["hsv"], st["line"] = hsv, line
    return orig_pb(hsv, line)


def cop(d):
    ok = orig_cop(d)
    st["cop"] = (ok, d.state.center_poly.copy(), d.width_model)
    return ok


det._paper_bands, det._centre_on_paper = pb, cop
cap = cv2.VideoCapture(str(video))
i = -1
while True:
    okf, f = cap.read()
    if not okf:
        break
    i += 1
    if i > max(frames):
        break
    st.pop("cop", None)
    t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
    d = det.detect(f, t, filt.prior(t), filt.width if filt.ready else None)
    s = filt.update(d, t)
    if i not in frames:
        continue
    tier = -1 if s is None else s.fallback_tier
    if "cop" not in st:
        print(f"f{i}: tier {tier}, guard not run")
        continue
    ok, cpoly, wm = st["cop"]
    n, W = len(det.rows), c.proc_w
    bands = st["hsv"].reshape(n, -1, W, 3)
    V = bands[..., 2]
    lev = np.percentile(V.reshape(n, -1), c.guard_pct, axis=1)
    lev = np.maximum(lev, c.guard_level_floor * lev.max())
    loc = det_lat._lateral_level(V, lev)
    a_, wy0 = wm
    x = np.polyval(cpoly, det.rows.astype(float))
    w = a_ * (det.rows - wy0)
    hw = np.maximum(c.guard_centre_win * w, 2.0)
    line = st["line"].reshape(n, -1, W) > 0
    print(f"f{i}: tier {tier} guard_ok {ok} ")
    for r in range(n):
        lo, hi = int(x[r] - hw[r]), int(x[r] + hw[r]) + 1
        if lo < 0 or hi > W:
            continue
        win, ln = bands[r, :, lo:hi], ~line[r, :, lo:hi]
        vv, ss, hh = win[..., 2][ln], win[..., 1][ln], win[..., 0][ln]
        b1 = (vv >= c.guard_v_rel * lev[r]).mean()
        b2 = (vv >= c.guard_v_rel * loc[r, lo:hi][None, :].repeat(win.shape[0], 0)[ln]).mean()
        warm = ((hh >= c.guard_warm[0]) & (hh <= c.guard_warm[1]) & (ss >= c.guard_warm[2])).mean()
        print(f"  row {r:2d} x {int(x[r]):3d} bright {b1:.2f} lat {b2:.2f} vmed {np.median(vv):3.0f} lev {lev[r]:3.0f} "
              f"loc {loc[r, int(x[r])]:3.0f} S {np.median(ss):3.0f} H {np.median(hh):3.0f} warm {warm:.2f}")
    img = det.preprocess(f).copy()
    for r in range(n):
        cv2.circle(img, (int(x[r]), int(det.rows[r])), 3, (0, 255, 255), 1)
        cv2.putText(img, str(r), (int(x[r]) + 6, int(det.rows[r]) + 4), 0, 0.35, (0, 255, 255), 1)
    cv2.imwrite(str(out / f"f{i:05d}.png"), img)
