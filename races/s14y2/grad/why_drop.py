"""S14y2 gradient: why paper_guard drops frames. Replays a bundle with a config and, on every frame the
guard drops, prints per judged row: paper share (brightness + warm), brightness share, band level (p90),
the local level in a wide window around the centre (p90 of V in +-K w(y)), and the share of warm pixels.
usage: python races/s14y2/grad/why_drop.py races/<bundle> <config.yaml> [--k 0.6] [--frames a,b,c] [--csv out.csv]"""
import argparse, csv, sys
from pathlib import Path
import cv2
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start

ap = argparse.ArgumentParser()
ap.add_argument("run", type=Path)
ap.add_argument("config", type=Path)
ap.add_argument("--k", type=float, default=0.6)
ap.add_argument("--frames", default="")
ap.add_argument("--csv", type=Path)
a = ap.parse_args()
show = {int(v) for v in a.frames.split(",") if v}
pipe = Pipeline(**controller_cfgs(a.config, "pd"))
det = pipe.detector
c = det.cfg
st = {}
orig_pb, orig_cop = det._paper_bands, det._centre_on_paper


def pb(hsv, line):
    st["hsv"] = hsv
    st["line"] = line
    return orig_pb(hsv, line)


def cop(d):
    ok = orig_cop(d)
    if not ok:
        n, W = len(det.rows), c.proc_w
        bands = st["hsv"].reshape(n, -1, W, 3)
        V = bands[..., 2]
        lev = np.percentile(V.reshape(n, -1), c.guard_pct, axis=1)
        lev = np.maximum(lev, c.guard_level_floor * lev.max())
        a_, wy0 = d.width_model
        x = np.polyval(d.state.center_poly, det.rows.astype(float))
        w = a_ * (det.rows - wy0)
        hw = np.maximum(c.guard_centre_win * w, 2.0)
        pc, lc = det._guard_cum
        bc = det._bright_cum
        nb = det.band_idx.shape[1]
        h_lo, h_hi, s_min = c.guard_warm
        rows = []
        for i in range(n):
            lo, hi = int(x[i] - hw[i]), int(x[i] + hw[i]) + 1
            if lo < 0 or hi > W:
                continue
            free = max(nb * (hi - lo) - (lc[i, hi] - lc[i, lo]), 1)
            K = int(a.k * w[i])
            wl, wh = max(0, int(x[i]) - K), min(W, int(x[i]) + K + 1)
            loc = np.percentile(V[i, :, wl:wh], c.guard_pct)
            win = bands[i, :, lo:hi]
            warm = ((win[..., 0] >= h_lo) & (win[..., 0] <= h_hi) & (win[..., 1] >= s_min)).mean()
            vmed = np.median(win[..., 2])
            rows.append((i, (pc[i, hi] - pc[i, lo]) / free, (bc[i, hi] - bc[i, lo]) / free if bc is not None else -1,
                         lev[i], loc, vmed, warm, int(x[i])))
        st["drops"].append((st["f"], rows))
    return ok


det._paper_bands, det._centre_on_paper = pb, cop
st["drops"] = []
rows_dbg = {int(r["frame"]): r for r in load_debug(a.run)}
start = race_start(rows_dbg)
cap = cv2.VideoCapture(str(a.run / "original.mp4"))
i = -1
while True:
    ok, fr = cap.read()
    if not ok:
        break
    i += 1
    r = rows_dbg.get(i)
    if r is None or i < start:
        continue
    st["f"] = i
    pipe.step(fr, float(r["time"]))
print(f"{len(st['drops'])} guard drops")
out = []
for f, rows in st["drops"]:
    fail = [r for r in rows if r[2] < c.guard_centre_frac]   # brightness fails on this row
    out.append({"frame": f, "n_rows": len(rows), "bright_fail_rows": ",".join(str(r[0]) for r in fail),
                "min_bright": round(min((r[2] for r in rows), default=1), 2),
                "share_all": round(np.mean([r[1] for r in rows]) if rows else 1, 2),
                "fail_v_over_lev": ",".join(f"{r[5] / r[3]:.2f}" for r in fail),
                "fail_v_over_loc": ",".join(f"{r[5] / r[4]:.2f}" for r in fail),
                "fail_loc_over_lev": ",".join(f"{r[4] / r[3]:.2f}" for r in fail),
                "fail_warm": ",".join(f"{r[6]:.2f}" for r in fail)})
    if f in show:
        print(f"f{f}:")
        for r in rows:
            print(f"  row {r[0]:2d} x {r[7]:3d} paper {r[1]:.2f} bright {r[2]:.2f} lev {r[3]:.0f} loc {r[4]:.0f} "
                  f"vmed {r[5]:.0f} warm {r[6]:.2f}")
if a.csv and out:
    with open(a.csv, "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(out[0]))
        wr.writeheader()
        wr.writerows(out)
