"""Race profiles on the pink track in the sim, direction B (S14y8): exits, stops per spot, laps and lap times.

    python -m app.tools.pink_sim race_default s14y7 [path/to/config.yaml ...] [--seeds 8] [--duration 90]

Full render, track x_pink, car profile real_pink (as measured on the board, car_real_pink.yaml), each config with
all its sections (pd, selector, edge_track, detector). A STOP = the edge tracker's hold ran out and the car came
to rest; on the real board a hand then puts it back, so after `HAND_S` at rest the sim does the same (on the
centre line where it stopped; the pipeline is not reset). A stop is counted once, at the spot where it happens,
with the car's offset to the outside of the bend. `clean laps` = laps with no exit and no stop.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import yaml

from app.sim import track_gen

TRACK = "x_pink"
HAND_S = 2.5        # s at rest before the car is put back (drives of 2026-12-13: stops lasted 2-4 s)
REST_V = 0.01       # m/s
PROFILES = Path("app/control/config/profiles.yaml")


def config_path(name: str) -> Path:
    """A profile name of profiles.yaml, or a path."""
    if name.endswith(".yaml"):
        return Path(name)
    return Path(yaml.safe_load(PROFILES.read_text(encoding="utf-8"))["profiles"][name]["config"])


class Watch:
    """`on_step` hook: stops, the hand, exits per spot and laps (a lap is clean without either)."""

    def __init__(self, hand: bool = True):
        self.hand, self.rest_t, self.placed = hand, None, False
        self.stops: list[dict] = []
        self.exits: list[dict] = []
        self.laps: list[dict] = []
        self.n_exits = self.n_laps = 0
        self.t_lap, self.dirty = 0.0, False
        self.holds: list[dict] = []
        self.mode, self.t_mode = "", 0.0

    def __call__(self, sim, frame, r) -> None:
        ref, veh = sim.ref, sim.veh
        tr, s = ref.track, float(ref.s_prev)
        mode = (r.track or {}).get("et_mode", "")
        if mode != self.mode:
            if self.mode == "hold":
                self.holds.append({"s": round(s, 2), "dur": round(sim.t - self.t_mode, 2), "to": mode})
            self.mode, self.t_mode = mode, sim.t
        if ref.exits > self.n_exits:
            self.n_exits, self.dirty = ref.exits, True
            self.exits.append({"t": round(sim.t, 2), "s": round(s, 2), "spot": track_gen.spot_name(tr.id, s)})
        if abs(veh.v) < REST_V and mode == "stop" and sim.t > 1.0 and not self.placed:
            if self.rest_t is None:
                self.rest_t, self.dirty = sim.t, True
                near = tr.kappa[(ref.hint + np.arange(-10, 11)) % tr.n]
                side = np.sign(near[np.argmax(np.abs(near))])          # outside of the bend: + = right
                self.stops.append({"t": round(sim.t, 2), "s": round(s, 2), "out_cm": round(100 * side * ref.cte, 1),
                                   "spot": track_gen.spot_name(tr.id, s)})
            elif self.hand and sim.t - self.rest_t > HAND_S:
                veh.reset(*tr.pose_at(s - ref.mid))
                ref.hint, ref.s_prev, _ = tr.project(veh.point(ref.mid))
                self.rest_t, self.placed = None, True          # not a new stop until it has moved again
        elif abs(veh.v) >= REST_V:
            self.rest_t, self.placed = None, False
        if ref.laps > self.n_laps:
            self.laps.append({"time": round(sim.t - self.t_lap, 2), "clean": not self.dirty})
            self.n_laps, self.t_lap, self.dirty = ref.laps, sim.t, False


def run_one(args: tuple) -> dict:
    from app.control.pd_image import PDImageConfig
    from app.control.selector import SelectorConfig
    from app.training import benchmark as B
    from app.vision.bev import SanityConfig
    from app.vision.edge_track import EdgeTrackConfig
    from app.vision.lane_detector import DetectorConfig

    cfg, seed, duration, car, hand = args
    w = Watch(hand)
    spec = B.RunSpec(PDImageConfig.from_yaml(cfg), duration_s=duration, car=car, edge_cfg=EdgeTrackConfig.from_yaml(cfg),
                     sel_cfg=SelectorConfig.from_yaml(cfg, "pd"), san_cfg=SanityConfig.from_yaml(cfg),
                     det_over=tuple(sorted(DetectorConfig.overrides(cfg).items())))
    res = B.run_full(TRACK, seed, spec, on_step=w)
    return {"seed": seed, "exits": w.exits, "stops": w.stops, "laps": w.laps, "holds": w.holds,
            "dist_m": res.distance_total_m, "v": res.mean_speed_mps}


def summary(name: str, runs: list[dict]) -> str:
    laps = [l for r in runs for l in r["laps"]]
    clean = [l["time"] for l in laps if l["clean"]]
    stops, exits = [x for r in runs for x in r["stops"]], [x for r in runs for x in r["exits"]]
    out = [f"== {name}: {len(runs)} runs, exits {len(exits)}, stops {len(stops)}, laps {len(laps)}, clean laps {len(clean)}"
           + (f", clean lap time median {np.median(clean):.1f} s, best {min(clean):.1f} s" if clean else "")
           + f", {sum(r['dist_m'] for r in runs):.0f} m"]
    for what, ev in (("exits", exits), ("stops", stops)):
        for spot, n in Counter(e["spot"] for e in ev).most_common():
            e = [x for x in ev if x["spot"] == spot]
            s = np.array([x["s"] for x in e])
            out.append(f"   {what} {spot:<20}{n:>4}  s {np.median(s):.2f} m [{s.min():.2f}, {s.max():.2f}]"
                       + (f"  outward {np.median([x['out_cm'] for x in e]):+.1f} cm" if what == "stops" else ""))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    from app.training.benchmark import _worker_init

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("configs", nargs="+", help="profile names (profiles.yaml) or config files")
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--seed0", type=int, default=0)
    ap.add_argument("--duration", type=float, default=90.0)
    ap.add_argument("--car", default="real_pink")
    ap.add_argument("--no-hand", action="store_true", help="a stopped car stays where it is")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--json", type=Path, help="write every run's events here")
    a = ap.parse_args(argv)
    jobs = [(config_path(c), s, a.duration, a.car, not a.no_hand) for c in a.configs
            for s in range(a.seed0, a.seed0 + a.seeds)]
    with ProcessPoolExecutor(max_workers=a.workers, initializer=_worker_init) as ex:
        runs = list(ex.map(run_one, jobs))
    by = {c: runs[i * a.seeds: (i + 1) * a.seeds] for i, c in enumerate(a.configs)}
    for c, rs in by.items():
        print(summary(c, rs))
    if a.json:
        a.json.write_text(json.dumps(by, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
