"""Score the S13m command-only localiser against sim truth (full render, `real_board` car, the race profile).

    python -m app.tools.map_eval                       # x_home, seeds 0-5, 60 s, race_default profile
    python -m app.tools.map_eval --track m_chicane --seeds 0 1 2 --config app/control/config/<file>.yaml

Per run: the s error of the estimate vs `Referee` truth (signed along the closed line; median / p95 / max
|error|, and at the frames truth completes lap 1 and lap 3), laps counted on the estimate vs truth, and the
same with the map correction off (pure dead reckoning: the drift the correction removes). The sim car's speed
gain is drawn per seed (car_real_board.yaml ranges) while the localiser uses the nominal model, as on the real
car. An exit puts the car back on the centre line (Referee); the localiser is then told the car stands
(operator puts it back at the last valid s), with no other help from truth.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

DEFAULT_CFG = "app/control/config/tuned_real_comp_crawl_s14y2g.yaml"   # race_default (profiles.yaml, 2026-12-09)


def run(args: tuple) -> dict:
    from app.control.pd_image import PDImageConfig
    from app.maps.progress import CommandLocaliser, LapTracker
    from app.maps.track_map import TrackMap
    from app.sim.vehicle import CAR_BOARD_YAML, CarParams
    from app.training import benchmark as B
    from app.vision.edge_track import EdgeTrackConfig
    from app.vision.lane_detector import DetectorConfig

    track, seed, duration, cfg, lag, mg = args
    tmap = TrackMap.load(track)
    car = CarParams.from_yaml(CAR_BOARD_YAML)
    locs = {"map": CommandLocaliser(tmap, car, turn_lag_m=lag, min_gain=mg), "dr": CommandLocaliser(tmap, car, min_gain=2.0)}   # dr: never fixes
    laps = {k: LapTracker(tmap.length) for k in locs}
    rec = {k: [] for k in locs}
    at_lap = {k: {} for k in locs}
    seen = {"exits": 0, "laps": 0}
    L = tmap.length

    def on_step(sim, frame, r):
        ref = sim.ref
        exited = ref.exits > seen["exits"]
        seen["exits"] = ref.exits
        for k, loc in locs.items():
            if loc.t is None:                        # the operator places the car: its middle is at truth's s
                loc.reset(ref.s_prev)
            if exited:
                loc.reset(loc.s)                     # put back where it stood, standing
            s_est = loc.update(sim.t, r.cmd.wheel, r.cmd.speed)
            laps[k].update(sim.t, s_est, exited)
            err = (s_est - ref.s_prev + L / 2) % L - L / 2
            rec[k].append(err)
            if ref.laps in (1, 3) and ref.laps not in at_lap[k]:
                at_lap[k][ref.laps] = err
        seen["laps"] = ref.laps

    det_over = DetectorConfig.overrides(cfg)
    spec = B.RunSpec(PDImageConfig.from_yaml(cfg), duration_s=duration, car="real_board",
                     edge_cfg=EdgeTrackConfig.from_yaml(cfg), det_over=tuple(det_over.items()) if det_over else ())
    res = B.run_full(track, seed, spec, on_step=on_step)
    out = {"seed": seed, "laps_true": res.laps, "exits": res.exits}
    for k in locs:
        e = np.abs(np.asarray(rec[k]))
        out[k] = {"med": float(np.median(e)), "p95": float(np.percentile(e, 95)), "max": float(e.max()),
                  "lap1": at_lap[k].get(1), "lap3": at_lap[k].get(3), "laps": laps[k].state.laps,
                  "fixes": locs[k].fixes}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--track", default="x_home")
    ap.add_argument("--seeds", type=int, nargs="*", default=list(range(6)))
    ap.add_argument("--duration", type=float, default=60.0)
    ap.add_argument("--config", type=Path, default=Path(DEFAULT_CFG))
    ap.add_argument("--lag", type=float, default=0.08, help="CommandLocaliser turn_lag_m (m)")
    ap.add_argument("--min-gain", type=float, default=0.1, help="CommandLocaliser min_gain")
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    jobs = [(a.track, s, a.duration, a.config, a.lag, a.min_gain) for s in a.seeds]
    with ProcessPoolExecutor(a.workers) as ex:
        rows = list(ex.map(run, jobs))
    cm = lambda v: "   -" if v is None else f"{100 * v:+5.1f}"
    print(f"track {a.track}, {a.duration:.0f} s, config {a.config.name}, turn lag {a.lag} m, min gain {a.min_gain}; s error cm (estimate - truth)")
    print("seed laps exits | with map: med  p95  max  lap1  lap3 laps fixes | dead reckoning: med  p95  max  lap1  lap3 laps")
    for r in rows:
        m, d = r["map"], r["dr"]
        print(f"{r['seed']:4d} {r['laps_true']:4d} {r['exits']:5d} | {100 * m['med']:13.1f} {100 * m['p95']:4.1f} "
              f"{100 * m['max']:4.1f} {cm(m['lap1'])} {cm(m['lap3'])} {m['laps']:4d} {m['fixes']:5d} | "
              f"{100 * d['med']:19.1f} {100 * d['p95']:4.1f} {100 * d['max']:4.1f} {cm(d['lap1'])} {cm(d['lap3'])} {d['laps']:4d}")
    ok = sum(r["map"]["laps"] == r["laps_true"] for r in rows)
    print(f"lap count right (map): {ok}/{len(rows)}; dead reckoning: "
          f"{sum(r['dr']['laps'] == r['laps_true'] for r in rows)}/{len(rows)}")


if __name__ == "__main__":
    main()
