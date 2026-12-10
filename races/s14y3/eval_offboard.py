"""S14y3 Q4: paper_guard with the car facing OFF the pink board onto the grey tile floor (photo colours).
Geometry = app/tests/test_clutter_guard._off_board (board strip with its left edge line, floor beyond,
dash-like dark marks on the floor where the centre would be). Start-up: 6 frames on the board with lines.
Metric per config: share of 3 noisy off-board frames with NO lane (good = 1.0), for floor edge 0.3 / 0.8.
Also the board check re-read with a static texture (+ 0.7 V temporal noise, the real camera at rest
reads motion 0.2-0.9). python races/s14y3/eval_offboard.py -> races/s14y3/eval_offboard.txt"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from eval_pink import PROFILES, DEFAULT, configs, scenes, frames, BASE      # noqa: E402
from pink_plastic import hsv2bgr                             # noqa: E402

from app.tests.synthetic_road import PAPER, paper_frame                         # noqa: E402
from app.tests.test_clutter_guard import WOOD_FLOOR, _off_board            # noqa: E402
from app.vision.board_check import read_board, recommend                   # noqa: E402
from app.vision.lane_detector import LaneDetector                          # noqa: E402

OUT = Path(__file__).parent
PAPERS = {"white": PAPER, "pink cool S80": hsv2bgr(176, 80, 235), "pink warm S110": hsv2bgr(1, 110, 235),
          "pink AWB S40": hsv2bgr(176, 40, 235), "salmon H8 S90": hsv2bgr(8, 90, 235),
          "salmon H14 S90": hsv2bgr(14, 90, 235)}
FLOORS = {"grey tile cool (0.71x)": hsv2bgr(20, 61, 167), "grey tile warm (0.82x)": hsv2bgr(16, 79, 193),
          "light grey neutral (0.85x)": hsv2bgr(20, 15, 200), "wood (ref)": WOOD_FLOOR}


def noisy(img, seed, s=2.4):
    return np.clip(img + np.random.default_rng(seed).normal(0, s, img.shape), 0, 255).astype(np.uint8)


def main():
    out = []
    p = lambda s: (print(s, flush=True), out.append(s))
    cfgs = configs()
    p("== off-board: share of frames with no lane (1.0 = guard / detector drops the floor) ==")
    p("paper | floor | edge | " + " | ".join(cfgs))
    for pn, pc in PAPERS.items():
        for fn, fc in FLOORS.items():
            for edge in (0.3, 0.8):
                cells = []
                for cn, cfg in cfgs.items():
                    det = LaneDetector(cfg)
                    base, _ = paper_frame(BASE, centre_shift=0.3)
                    base[np.all(base == PAPER, axis=2)] = pc
                    for i in range(6):
                        det.detect(noisy(base, 100 + i))
                    off = _off_board(fc, shift=0.5, edge=edge)
                    off[np.all(off == PAPER, axis=2)] = pc
                    drop = sum(det.detect(noisy(off, 200 + i)).state is None for i in range(3)) / 3
                    cells.append(f"{drop:.2f}" + ("" if det.polarity == "dark_on_light" else "(pol!)"))
                p(f"{pn} | {fn} | {edge} | " + " | ".join(cells))
    p("")
    p("== board check, static texture + 0.7 V temporal noise ==")
    for name, sc in scenes(quick=False).items():
        if sc.ink is None:
            continue
        img = frames(sc, 1, 400)[0][0]
        rd = recommend(read_board([noisy(img, 500 + i, 0.7) for i in range(5)], BASE), PROFILES, DEFAULT)
        p(f"{name:<38} paper {rd.paper:<5} {str(rd.paper_hsv):<16} ink {rd.ink:<5} {str(rd.ink_hsv):<16} "
          f"share {rd.ink_share:<7} contrast {rd.contrast:<5} motion {rd.motion:<4} -> {rd.profile}  {'; '.join(rd.warnings)}")
    (OUT / "eval_offboard.txt").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
