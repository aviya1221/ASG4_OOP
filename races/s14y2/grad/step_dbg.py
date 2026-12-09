"""S14y2: on 093559, frames the lateral rescue passes without the step rule: the mean V per judged row
along the centre, the row-to-row ratios and which rows needed the rescue.
usage: python races/s14y2/grad/step_dbg.py <cands yaml> [every]"""
import sys
from pathlib import Path
import cv2
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start
run = Path("races/web_manual_20261208_093559")
pipe = Pipeline(**controller_cfgs(Path(sys.argv[1]), "pd"))
det = pipe.detector
c = det.cfg
every = int(sys.argv[2]) if len(sys.argv) > 2 else 10
orig = det._centre_on_paper
out = []


def cop(d):
    ok = orig(d)
    pcum, lcum = det._guard_cum
    if det._lat_cum is None:
        return ok
    a, wy0 = d.width_model
    x = np.polyval(d.state.center_poly, det.rows.astype(float))
    hw = np.maximum(c.guard_centre_win * a * (det.rows - wy0), 2.0)
    inside = (x - hw >= 0) & (x + hw <= c.proc_w)
    i = np.nonzero(inside)[0]
    if not len(i):
        return ok
    lo, hi = (x - hw)[i].astype(int), (x + hw)[i].astype(int) + 1
    nb = det.band_idx.shape[1]
    free = np.maximum(nb * (hi - lo) - (lcum[i, hi] - lcum[i, lo]), 1)
    bc, lc, vs = det._bright_cum, det._lat_cum, det._vsum_cum
    okb = (bc[i, hi] - bc[i, lo]) / free >= c.guard_centre_frac
    okl = (lc[i, hi] - lc[i, lo]) / free >= c.guard_centre_frac
    mv = (vs[i, hi] - vs[i, lo]) / free
    share = (pcum[i, hi] - pcum[i, lo]).sum() / max(int(free.sum()), 1)
    if share < c.guard_centre_frac and not okb.all() and (okb | okl).all():
        out.append((st["f"], i, mv, okb))
    return ok


det._centre_on_paper = cop
st = {}
rows = {int(r["frame"]): r for r in load_debug(run)}
start = race_start(rows)
cap = cv2.VideoCapture(str(run / "original.mp4"))
f = -1
while True:
    okf, fr = cap.read()
    if not okf:
        break
    f += 1
    r = rows.get(f)
    if r is None or f < start:
        continue
    st["f"] = f
    pipe.step(fr, float(r["time"]))
print(len(out), "rescued frames (lateral, no step rule)")
mins = []
for k, (f, i, mv, okb) in enumerate(out):
    rat = mv[1:] / np.maximum(mv[:-1], 1)
    first_res = int(np.nonzero(~okb)[0][0])
    mins.append(rat[:first_res].min() if first_res > 0 else 1.0)
    if k % every == 0:
        print(f"f{f} rows {i.min()}-{i.max()} rescued {list(i[~okb])} ratios " + " ".join(f"{v:.2f}" for v in rat))
print("min ratio before the first rescued row: pct 5/25/50", np.percentile(mins, [5, 25, 50]).round(2))
