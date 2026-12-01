"""Real-video guard for tuned configs (S9): replay a controller on the Gate 2a sample video.

The perception (detector + filter + BEV + sanity) on a recorded video does not depend on
the controller (open loop), so the per-frame states are computed once and cached
(`data/tune/real_cache.pkl`); replaying a controller config over them takes < 1 s.
Metrics on the wheel command, the ones the S8d review watched:
- `sat`: frames with the wheel at full lock (<= 0.5 or >= 99.5),
- `big_steps`: frame-to-frame wheel jumps >= 50 %, `max_step`,
- `held`: frames with tier 3 (perception only, the same for every config).
The video's human driver is ~1 lane off the road centre, so a high-gain controller pins the
wheel there; in the sim that may not cost distance, but on the real car it would. tune.py
uses `passes()` as a constraint: no more saturation or big steps than the default config
(+ a margin).

    python -m app.training.real_guard [--pd-config y] [--pp-config y] [--controller pd|pp]
"""
from __future__ import annotations

import argparse
import pickle
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.control.pd_image import PDImageConfig, PDImageController
from app.control.pure_pursuit import PurePursuit, PurePursuitConfig
from app.control.selector import ControllerSelector, SelectorConfig
from app.vision.bev import BevProjector
from app.vision.lane_detector import DetectorConfig

VIDEO = Path("data/raw/sample_fpv.mp4")
CACHE = Path("data/tune/real_cache.pkl")
SAT_MARGIN = 1.25       # allowed saturation vs the default config
STEP_MARGIN = 2         # allowed extra >= 50 % steps vs the default config


@dataclass
class GuardResult:
    frames: int
    held: int
    sat: int
    big_steps: int
    max_step: float
    step_p90: float
    speed_med: float


def build_cache(video: Path = VIDEO, cache: Path = CACHE) -> list:
    from app.car_interface import VideoFileCar
    from app.pipeline import Pipeline
    car = VideoFileCar(video)
    pipe = Pipeline(controller="pp")
    rows = []
    while (f := car.get_frame()) is not None:
        frame, t, _ = f
        r = pipe.step(frame, t)
        rows.append((t, r.state, r.bev, r.sanity))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(pickle.dumps(rows))
    return rows


def load_cache(cache: Path = CACHE) -> list:
    return pickle.loads(cache.read_bytes()) if cache.exists() else build_cache(cache=cache)


def replay(rows: list, controller: str = "pd", pd_cfg: PDImageConfig | None = None,
           pp_cfg: PurePursuitConfig | None = None) -> GuardResult:
    dc = DetectorConfig.from_yaml()
    pd = PDImageController.for_detector(dc, pd_cfg)
    pp = None
    if controller == "pp":
        bev = BevProjector(dc)
        pp = PurePursuit(pp_cfg, z_samples=bev.cam.z_of_row(bev.rows3))
    sel = ControllerSelector(pd, pp, SelectorConfig(mode=controller))
    w, sp, held = [], [], 0
    for t, state, bev_state, sanity in rows:
        cmd = sel.step(state, bev_state, sanity, t).cmd
        w.append(cmd.wheel)
        sp.append(cmd.speed)
        held += state is not None and state.fallback_tier == 3
    w = np.asarray(w)
    st = np.abs(np.diff(w))
    return GuardResult(len(w), held, int(((w <= 0.5) | (w >= 99.5)).sum()), int((st >= 50).sum()),
                       round(float(st.max()), 1), round(float(np.percentile(st, 90)), 1),
                       round(float(np.median(sp)), 1))


def passes(r: GuardResult, base: GuardResult) -> bool:
    return r.sat <= max(base.sat * SAT_MARGIN, base.sat + 5) and r.big_steps <= base.big_steps + STEP_MARGIN


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Replay controller configs on the cached Gate 2a video states")
    ap.add_argument("--controller", choices=("pd", "pp"), default="pd")
    ap.add_argument("--pd-config", type=Path)
    ap.add_argument("--pp-config", type=Path)
    ap.add_argument("--rebuild", action="store_true")
    a = ap.parse_args(argv)
    rows = build_cache() if a.rebuild else load_cache()
    base = replay(rows, a.controller)
    pd = PDImageConfig.from_yaml(a.pd_config) if a.pd_config else None
    pp = PurePursuitConfig.from_yaml(a.pp_config) if a.pp_config else None
    r = replay(rows, a.controller, pd, pp)
    print("default:", base)
    print("config: ", r, "PASS" if passes(r, base) else "FAIL")


if __name__ == "__main__":
    main()
