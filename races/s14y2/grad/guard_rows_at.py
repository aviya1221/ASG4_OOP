"""S14y2: per judged row guard values (paper / band brightness / lateral / mean V) at chosen frames of a bundle replay.
usage: python races/s14y2/grad/guard_rows_at.py races/<bundle> <cfg> f1,f2,..."""
import sys
from pathlib import Path
import cv2
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start
run, cfgp, want = Path(sys.argv[1]), Path(sys.argv[2]), {int(v) for v in sys.argv[3].split(",")}
pipe = Pipeline(**controller_cfgs(cfgp, "pd")); det = pipe.detector; c = det.cfg
orig = det._centre_on_paper; st = {}


def cop(d):
    ok = orig(d)
    if st["f"] in want:
        pcum, lcum = det._guard_cum
        a, wy0 = d.width_model
        x = np.polyval(d.state.center_poly, det.rows.astype(float))
        hw = np.maximum(c.guard_centre_win * a * (det.rows - wy0), 2.0)
        i = np.nonzero((x - hw >= 0) & (x + hw <= c.proc_w))[0]
        lo, hi = (x - hw)[i].astype(int), (x + hw)[i].astype(int) + 1
        nb = det.band_idx.shape[1]
        free = np.maximum(nb * (hi - lo) - (lcum[i, hi] - lcum[i, lo]), 1)
        f = lambda cum: (cum[i, hi] - cum[i, lo]) / free
        print(f"f{st['f']} ok {ok} rows {list(i)} poly {np.round(d.state.center_poly, 4)} wm {d.width_model} ncalls {st.setdefault('n', 0)}")
        print("  paper", np.round(f(pcum), 2)); print("  bright", np.round(f(det._bright_cum), 2))
        if det._lat_cum is not None:
            print("  lat", np.round(f(det._lat_cum), 2)); print("  meanV", np.round(f(det._vsum_cum)).astype(int))
    return ok


det._centre_on_paper = cop
rows = {int(r["frame"]): r for r in load_debug(run)}; start = race_start(rows)
cap = cv2.VideoCapture(str(run / "original.mp4")); k = -1
while True:
    okf, fr = cap.read()
    if not okf or k > max(want):
        break
    k += 1
    r = rows.get(k)
    if r is None or k < start:
        continue
    st["f"] = k; pipe.step(fr, float(r["time"]))
