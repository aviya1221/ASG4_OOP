"""Screen drive configs on the home board in the sim: how far out each spot is taken (S14r).

    python -m app.tools.board_screen app/control/config/tuned_real_comp_crawl_s14q4.yaml [more.yaml ...]

Full render, `--car real_board`, track x_home. The car is allowed to run wide (restart mode with a 15 cm
shoulder, so only a lost car restarts) and for every pass of a spot the largest offset of the car's middle
to the OUTSIDE of that spot's bend is taken. The same number comes from a real drive's phone video with
`app.tools.phone_path`, so sim and car are compared on one scale (cm from the dashed centre; the outer
line is at ~4.9 cm). Lower is better; `resets` = restarts anywhere (a lost car).
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from app.sim import track_gen

TRACK = "x_home"


def spot_signs(track: track_gen.Track) -> dict[str, float]:
    """Per named spot: which side is outside (+1 = right of travel: a left bend; -1 = left)."""
    out = {}
    for name, a, b in track_gen.SPOTS[track.id]:
        k = track.kappa[int(a / track_gen.DS): int(b / track_gen.DS)]
        out[name] = float(np.sign(k[np.argmax(np.abs(k))]))
    return out


class SpotWidth:
    """Feed (s, lateral) samples in driving order; collects the max outward offset of every full pass."""

    def __init__(self, track: track_gen.Track):
        self.id, self.signs = track.id, spot_signs(track)
        self.passes: dict[str, list[float]] = {n: [] for n in self.signs}
        self.spot, self.buf, self.s0 = "", [], 0.0

    def add(self, s: float, lat: float) -> None:
        name = track_gen.spot_name(self.id, s)
        if name != self.spot:
            # a full pass enters near the spot's start and leaves through its far end (a restart / lifted
            # car jumps elsewhere; jitter at a boundary is not a new pass)
            a, b = next(((a, b) for n, a, b in track_gen.SPOTS[self.id] if n == self.spot), (None, None))
            if a is not None and self.buf and self.s0 < a + 0.10 and b - 0.05 <= s < b + 0.3:
                self.passes[self.spot].append(max(self.buf))
            self.spot, self.buf, self.s0 = name, [], s
        if name in self.signs:
            self.buf.append(self.signs[name] * lat)


def table(passes: dict[str, list[float]]) -> str:
    rows = [f"   {'spot':<22}{'passes':>7}{'p25':>7}{'median':>8}{'p75':>7}  (max outward offset, cm)"]
    for name, v in passes.items():
        if v:
            q = 100 * np.percentile(v, [25, 50, 75])
            rows.append(f"   {name:<22}{len(v):>7}{q[0]:>7.1f}{q[1]:>8.1f}{q[2]:>7.1f}")
    return "\n".join(rows)


def run_one(args: tuple) -> tuple[dict, int]:
    from app.control.pd_image import PDImageConfig
    from app.training import benchmark as B
    from app.vision.edge_track import EdgeTrackConfig

    cfg, seed, duration, car = args
    widths: SpotWidth | None = None

    def on_step(sim, frame, r):
        nonlocal widths
        ref = sim.ref
        widths = widths or SpotWidth(ref.track)
        _, s, lat = ref.track.project(ref.veh.point(ref.mid))
        widths.add(s, lat)

    spec = B.RunSpec(PDImageConfig.from_yaml(cfg), duration_s=duration, car=car, restart=True, shoulder_m=0.15,
                     edge_cfg=EdgeTrackConfig.from_yaml(cfg))
    res = B.run_full(TRACK, seed, spec, on_step=on_step)
    return widths.passes, res.exits


def screen(cfg: Path, seeds: int = 8, duration: float = 60.0, car: str = "real_board",
           workers: int = 8) -> tuple[dict, int]:
    from app.training.benchmark import _worker_init

    jobs = [(cfg, s, duration, car) for s in range(seeds)]
    with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init) as ex:
        out = list(ex.map(run_one, jobs))
    passes = {n: [v for p, _ in out for v in p[n]] for n in out[0][0]}
    return passes, sum(e for _, e in out)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("configs", nargs="+", type=Path)
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--duration", type=float, default=60.0)
    ap.add_argument("--car", default="real_board")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(argv)
    for cfg in a.configs:
        passes, resets = screen(cfg, a.seeds, a.duration, a.car, a.workers)
        print(f"== {cfg.name}: resets {resets}\n{table(passes)}")


if __name__ == "__main__":
    main()
