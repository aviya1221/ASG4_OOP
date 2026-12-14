"""S14y9: frame trace of a white-board replay (same stepping as replay_race), optional contact sheet.
PYTHONPATH=. python races/s14y9/white_trace.py CONFIG ID F0 F1 [--sheet OUT.jpg] [--every N]"""
import sys
from pathlib import Path
import cv2, numpy as np
from app.pipeline import Pipeline
from app.tools.pink_sim import config_path
from app.tools.replay_race import load_debug, race_start
from app.web.server import controller_cfgs


def steps(cfg, rec, hi):
    run = next(p for p in Path("races").glob(f"web_*_{rec}") if p.is_dir())
    rows = {int(r["frame"]): r for r in load_debug(run)}
    start, cap = race_start(rows), cv2.VideoCapture(str(run / "original.mp4"))
    pipe = Pipeline(**controller_cfgs(config_path(cfg), "pd"))
    for i in range(hi + 1):
        ok, im = cap.read()
        if not ok:
            return
        if i in rows and i >= start:
            yield i, float(rows[i]["time"]), im, pipe, pipe.step(im, float(rows[i]["time"]))


def e3(st, w, f):
    return np.round((np.polyval(st.center_poly, f.ys) - f.dc.cam_x)
                    / [max(w * (y - f.dc.vp_y) / (f.dc.near_row - f.dc.vp_y), 1) for y in f.ys], 2)


if __name__ == "__main__":
    cfg, rec, a, b = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    sheet, every, tiles = arg("--sheet", None), int(arg("--every", 1)), []
    for i, t, im, p, r in steps(cfg, rec, b):
        if i < a:
            continue
        d, f, et = r.det, p.filter, p.edge_track
        tail = p.detector._turn_tail
        print(f"f{i} t{t:6.2f} det {d.state.fallback_tier if d.state else '-'} ch {p.detector._chain_n if d.state else 0}"
              f" tail {tuple(round(v) for v in tail) if tail else '-'} pts {[len(q) for q in d.line_pts]}"
              f" e {e3(d.state, d.state.lane_width, f) if d.state else None} | filt {r.track['filt_tier']} rej {f.rejects}"
              f" e {e3(f.last, f.width, f) if f.last else None} c {f.conf:.2f} | {et.mode:5} {et.turn:+.0f} W {r.cmd.wheel:.0f} V {r.cmd.speed:.0f}")
        if sheet and (i - a) % every == 0:
            v = cv2.resize(im, (640, 360)); ys = np.arange(215, 359, 3)
            for st, col in ((d.state, (0, 255, 255)), (f.last, (255, 0, 255))):
                if st is not None:
                    q = np.column_stack([np.polyval(st.center_poly, ys), ys]); q = q[abs(q[:, 0]) < 3000]
                    cv2.polylines(v, [np.int32(q)], False, col, 2)
            for y, x, *_ in d.center_pts if d.center_pts is not None else []:
                cv2.circle(v, (int(np.clip(x, -5000, 5000)), int(y)), 4, (0, 200, 0), -1)
            cv2.putText(v, f"{i} {et.mode}", (5, 40), 0, 1.2, (0, 0, 255), 3)
            tiles.append(cv2.resize(v, (400, 225)))
    if sheet:
        n = 4
        tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % n)
        cv2.imwrite(sheet, np.vstack([np.hstack(tiles[k:k + n]) for k in range(0, len(tiles), n)]))
