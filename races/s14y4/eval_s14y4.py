"""S14y4: learnt board hue (guard_paper_hue + line_hue_learnt) vs race_default on the S14y3 pink-plastic scenes.

python races/s14y4/eval_s14y4.py [--quick]  (PYTHONPATH=.)  -> races/s14y4/eval_s14y4.txt + eval_grid.csv

Start-up = START frames on the plain board for every config (S14y3 used 6: with auto polarity the first
auto_frames = 5 only vote, so paper_guard saw 1 start-up frame and filled its guard_warm_paper reference, and
now the board hue, from the test frames; on the car it stands on the board for many more frames).
  1. off-board (S14y3 eval_offboard geometry): share of 3 frames with no lane, floor edge 0.3 / 0.8
  2. the S14y3 grid (eval_pink.scenes): lock / tier 0 / error / false lane per scene; failing scenes per config
  3. a lamp ahead: board hue shifted to H x on all but the nearest rows (S unchanged), black + blue ink
  4. white boards: no hue learnt, detection identical to race_default frame for frame"""
from __future__ import annotations

import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

S14Y3 = Path(__file__).resolve().parents[1] / "s14y3"
sys.path.insert(0, str(S14Y3))
from eval_offboard import FLOORS, PAPERS, noisy                    # noqa: E402
from eval_pink import BLUE122, BLUE150, frames, scenes             # noqa: E402
from pink_plastic import BASE, Scene, hsv2bgr, plain               # noqa: E402

from app.tests.synthetic_road import MARKER, PAPER, paper_frame    # noqa: E402
from app.tests.test_clutter_guard import _off_board                # noqa: E402
from app.vision.lane_detector import DetectorConfig, LaneDetector  # noqa: E402

OUT = Path(__file__).parent
START = 11
_CFG = "app/control/config/tuned_real_comp_crawl_{}.yaml"


def cfg_of(name: str) -> DetectorConfig:
    return replace(DetectorConfig.from_yaml(), **DetectorConfig.overrides(_CFG.format(name)))


CONFIGS = {"race_default": cfg_of("s14y2g"), "s14y4": cfg_of("s14y4")}


def started(cfg, imgs) -> LaneDetector:
    det = LaneDetector(cfg)
    for img in imgs:
        det.detect(img)
    return det


def measure(det, cfg, test) -> tuple[float, float, float]:
    locks = t0 = 0
    err = 0.0
    for img, centre in test:
        d = det.detect(img)
        if d.state is not None and det.polarity == "dark_on_light":
            locks += 1
            t0 += d.state.fallback_tier == 0
            ys = d.rows.astype(float)
            err = max(err, float(np.abs(np.polyval(d.state.center_poly, ys) - centre(ys)).max()
                                 / cfg.width_at(ys).min()))
    n = len(test)
    return locks / n, t0 / n, round(err, 3)


def run_scene(cfg, sc: Scene) -> dict:
    start = [i for i, _ in frames(plain(sc) if sc.ink is not None else plain(replace(sc, ink=MARKER)), START, 100)]
    det = started(cfg, start)
    r = {"hue": "-" if det.board_hue is None else round(det.board_hue, 1)}
    if sc.ink is not None:
        r["lock"], r["t0"], r["err"] = measure(det, cfg, frames(sc, 3, 200))
    det2 = started(cfg, [i for i, _ in frames(plain(replace(sc, ink=MARKER)), START, 100)])
    r["false"] = sum(det2.detect(i).state is not None for i, _ in frames(replace(sc, ink=None), 3, 300)) / 3
    return r


def failed(r: dict) -> bool:
    return "t0" in r and (r["t0"] < 1.0 or r["err"] > 0.25)


def _grid_work(names_quick):
    names, quick = names_quick
    S = scenes(quick)
    return [{"scene": n, "config": cn, **run_scene(c, S[n])} for n in names for cn, c in CONFIGS.items()]


def lamp(img: np.ndarray, board_hsv, h_to: int) -> np.ndarray:
    """Warm lamp ahead: board pixels (the board colour) above the nearest scan rows read hue h_to."""
    out = img.copy()
    y1 = int(BASE.scan_top * BASE.proc_h + 0.8 * (BASE.scan_bottom - BASE.scan_top) * BASE.proc_h)
    hsv = cv2.cvtColor(out[:y1], cv2.COLOR_BGR2HSV)
    h0, s0, v0 = board_hsv
    dh = np.abs(hsv[..., 0].astype(int) - h0)
    board = (np.minimum(dh, 180 - dh) <= 4) & (np.abs(hsv[..., 1].astype(int) - s0) <= 15)
    hsv[..., 0][board] = h_to % 180
    out[:y1] = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    return out


def main():
    quick = "--quick" in sys.argv
    out: list[str] = []
    p = lambda s="": (print(s, flush=True), out.append(s))
    p(f"S14y4 eval, start-up {START} frames, configs: {list(CONFIGS)}")

    p("\n== 1. off-board: share of frames with no lane (1.00 = floor rejected), edge 0.3 / 0.8 ==")
    p("paper | floor | " + " | ".join(CONFIGS) + " | learnt hue")
    for pn, pc in PAPERS.items():
        for fn, fc in FLOORS.items():
            cells, hue = [], None
            for cn, cfg in CONFIGS.items():
                base, _ = paper_frame(BASE, centre_shift=0.3)
                base[np.all(base == PAPER, axis=2)] = pc
                vals = []
                for edge in (0.3, 0.8):
                    det = started(cfg, [noisy(base, 100 + i) for i in range(START)])
                    off = _off_board(fc, shift=0.5, edge=edge)
                    off[np.all(off == PAPER, axis=2)] = pc
                    vals.append(sum(det.detect(noisy(off, 200 + i)).state is None for i in range(3)) / 3)
                    if cn == "s14y4":
                        hue = det.board_hue
                cells.append(f"{vals[0]:.2f} / {vals[1]:.2f}")
            p(f"{pn} | {fn} | " + " | ".join(cells) + f" | {'-' if hue is None else round(hue, 1)}")

    p("\n== 3. lamp ahead (board hue -> H x except the nearest ~3 scan rows): lock / t0 / err ==")
    for h0, s0 in ((176, 80), (1, 110), (176, 40)):
        for h_to in (4, 8, 10, 12, 14):
            for ink, nm in ((MARKER, "black"), (BLUE150, "blue150")):
                sc = Scene(pink=(h0, s0, 235), ink=ink)
                start = [i for i, _ in frames(plain(sc), START, 100)]
                cells = []
                for cn, cfg in CONFIGS.items():
                    det = started(cfg, start)
                    test = [(lamp(i, (h0, s0, 235), h_to), c) for i, c in frames(sc, 3, 200)]
                    cells.append("%.2f / %.2f / %.3f" % measure(det, cfg, test))
                p(f"board H{h0} S{s0} lamp H{h_to} {nm:<8} | " + " | ".join(cells))

    p("\n== 4. white boards: board hue learnt? centre identical to race_default? ==")
    from app.tests.test_s14y_lighting import _gain, _tint
    for nm, ink in (("black", MARKER), ("blue150", hsv2bgr(110, 150, 200)), ("blue122", hsv2bgr(110, 122, 210))):
        img, _ = paper_frame(BASE, centre_shift=0.3)
        img[np.all(img == MARKER, axis=2)] = ink
        for ln, v in (("plain", img), ("warm", _tint(img, (0.8, 0.92, 1.0))), ("cold", _tint(img, (1.0, 0.92, 0.8))),
                      ("dim", _gain(img, 0.5))):
            a, b = LaneDetector(CONFIGS["race_default"]), LaneDetector(CONFIGS["s14y4"])
            same = True
            for i in range(START + 5):
                f = noisy(v, 600 + i)
                da, db = a.detect(f), b.detect(f)
                if (da.state is None) != (db.state is None) or (
                        da.state is not None and not np.allclose(da.state.center_poly, db.state.center_poly)):
                    same = False
            p(f"white {nm:<8} {ln:<6} learnt hue {b.board_hue} identical {same}")

    p("\n== 2. S14y3 grid (eval_pink.scenes): failing scenes (tier 0 < 1 or error > 0.25) ==")
    S = scenes(quick)
    names = list(S)
    rows = []
    with ProcessPoolExecutor(8) as ex:
        for part in ex.map(_grid_work, [(names[i::8], quick) for i in range(8)]):
            rows += part
    order = {n: i for i, n in enumerate(names)}
    rows.sort(key=lambda r: (order[r["scene"]], r["config"]))
    keys = ["scene", "config", "hue", "lock", "t0", "err", "false"]
    with open(OUT / ("eval_grid_quick.csv" if quick else "eval_grid.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})
    by = {(r["scene"], r["config"]): r for r in rows}
    for cn in CONFIGS:
        p(f"{cn}: {sum(failed(by[(n, cn)]) for n in names)} / {sum('t0' in by[(n, cn)] for n in names)} failing, "
          f"false lanes on blank boards {sum(by[(n, cn)]['false'] > 0 for n in names)}")
    new = [n for n in names if failed(by[(n, 's14y4')]) and not failed(by[(n, 'race_default')])]
    fixed = [n for n in names if failed(by[(n, 'race_default')]) and not failed(by[(n, 's14y4')])]
    morefalse = [n for n in names if by[(n, 's14y4')]['false'] > by[(n, 'race_default')]['false']]
    p(f"new failures (s14y4 only): {len(new)} {new}")
    p(f"fixed (race_default only): {len(fixed)} {fixed}")
    p(f"more false lanes on a blank board: {len(morefalse)} {morefalse}")
    for n in new + fixed:
        p(f"  {n}: race_default {by[(n, 'race_default')]}  s14y4 {by[(n, 's14y4')]}")
    (OUT / ("eval_s14y4_quick.txt" if quick else "eval_s14y4.txt")).write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
