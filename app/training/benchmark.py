"""Benchmark: N tracks x seeds in the simulator -> one `BenchmarkResult` per run + an aggregate.

    python -m app.training.benchmark [--tracks video oval s_bend chicane holdout] [--seeds 5]
        [--duration 60] [--pd-config path.yaml] [--no-randomize] [--no-noise] [--out data/bench/<id>]

Only `sim_mode="bypass"` exists so far; S8 adds "full" (render + real detector).

Loop per run: at each frame time (VFR gaps from the noise model) the bypass emits a
LaneState for the car's pose at that instant, the PD controller turns it into a command,
and the command reaches the actuators after the sampled processing time + the car's
latency. Between frames the vehicle integrates in steps of <= 10 ms.

Rules (card S6):
- exit = both front wheels or both rear wheels past an edge line (|offset| > lane width,
  same side). The car is put back on the centre line at that point, stopped, and the run
  goes on, so `exits` counts every exit.
- lap = the car's track position passes the start again (the unwrapped position grows by
  one track length). Driving backwards unwinds it.
- `distance_to_first_exit_m` = odometer at the first exit, or the whole distance if none
  (censored); the objective is its p10 over runs.
CTE values are in metres (the run's `lane_w_m` converts them to lane widths).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from app.control.pd_image import PDImageConfig, PDImageController
from app.sim import track_gen
from app.sim.bypass import Bypass
from app.sim.noise_model import DEFAULT_PATH as NOISE_YAML
from app.sim.noise_model import NoiseModel
from app.sim.vehicle import CAR_YAML, CarParams, Vehicle
from app.vision.lane_detector import DetectorConfig

SUBSTEP_S = 0.01


@dataclass
class BenchmarkResult:
    config_hash: str
    sim_mode: str
    track_id: str
    seed: int
    duration_s: float
    distance_to_first_exit_m: float
    distance_total_m: float
    laps: int
    exits: int
    first_exit_t: float | None
    max_abs_cte: float
    mean_abs_cte: float
    lap_times: list[float] = field(default_factory=list)
    proc_ms_p50: float = 0.0
    proc_ms_p95: float = 0.0
    fps: float = 0.0
    # extras (not in PLAN §4, useful for tuning and debugging)
    holdout: bool = False
    lane_w_m: float = 0.0
    mean_speed_mps: float = 0.0
    realtime_factor: float = 0.0
    car: dict = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


def config_hash(pd_cfg: PDImageConfig, extra: str = "") -> str:
    blob = json.dumps(asdict(pd_cfg), sort_keys=True) + extra
    for p in (CAR_YAML, NOISE_YAML):
        blob += Path(p).read_text(encoding="utf-8")
    return hashlib.sha1(blob.encode()).hexdigest()[:10]


def _wheels_out(track: track_gen.Track, veh: Vehicle, hint: int) -> bool:
    lats = track.lateral_many(veh.wheels(), hint)
    W = track.lane_w

    def pair(a, b):
        return (lats[a] > W and lats[b] > W) or (lats[a] < -W and lats[b] < -W)

    return pair(0, 1) or pair(2, 3)


def run_one(track_id: str, seed: int, pd_cfg: PDImageConfig | None = None, *, duration_s: float = 60.0,
            randomize: bool = True, noise: bool = True, det_cfg: DetectorConfig | None = None,
            noise_model: NoiseModel | None = None, cfg_hash: str = "") -> BenchmarkResult:
    pd_cfg = pd_cfg or PDImageConfig()
    rng = np.random.default_rng(seed)
    car = CarParams.from_yaml(rng=rng if randomize else None)
    track = track_gen.get_track(track_id, lane_w=car.lane_w_m)
    det_cfg = det_cfg or DetectorConfig.from_yaml()
    nm = (noise_model or NoiseModel.load()) if noise else None
    bp = Bypass(track, car, nm, rng, det_cfg)
    ctrl = PDImageController.for_detector(det_cfg, pd_cfg)

    x, y, psi = track.pose_at(0.0)
    veh = Vehicle(car, x, y, psi)
    mid = car.wheelbase_m / 2
    hint, s_prev, _ = track.project(veh.point(mid))
    # a wheel can only be past an edge line if the body centre is within this of it
    reach = float(np.hypot(mid, car.track_m / 2)) + 0.01
    s_unwrapped, odo = 0.0, 0.0
    laps, lap_times, t_lap = 0, [], 0.0
    exits, first_exit_t, first_exit_d = 0, None, None
    ctes, proc_ms = [], []
    t, frames = 0.0, 0
    wall0 = time.perf_counter()
    while t < duration_s:
        c0 = time.perf_counter()
        state = bp.observe(veh, t)
        cmd = ctrl.step(state, t)
        proc_ms.append((time.perf_counter() - c0) * 1e3)
        frames += 1
        delay = nm.sample_proc_s(rng) if nm is not None else 0.012
        veh.command(t + delay, cmd.wheel, cmd.speed)
        gap = nm.sample_gap_s(rng) if nm is not None else 0.04
        t_next = min(t + max(gap, 1e-3), duration_s)
        moved = 0.0
        while veh.t < t_next - 1e-9:
            dt = min(SUBSTEP_S, t_next - veh.t)
            veh.step(dt)
            moved += abs(veh.v) * dt
        odo += moved
        # progress, CTE, laps and exits once per frame (the car moves < 0.4 m between frames)
        hint, s_now, cte = track.project(veh.point(mid), hint, window=int(moved / track_gen.DS) + 8)
        ds = (s_now - s_prev + track.length / 2) % track.length - track.length / 2
        s_unwrapped += ds
        s_prev = s_now
        ctes.append(abs(cte))
        if s_unwrapped >= (laps + 1) * track.length:
            laps += 1
            lap_times.append(round(veh.t - t_lap, 3))
            t_lap = veh.t
        if abs(cte) > track.lane_w - reach and _wheels_out(track, veh, hint):
            exits += 1
            if first_exit_t is None:
                first_exit_t, first_exit_d = round(veh.t, 3), odo
            xr, yr, pr = track.pose_at(s_now - mid)
            veh.reset(xr, yr, pr)
            ctrl.reset()
            bp.reset()
            hint, s_prev, _ = track.project(veh.point(mid))
        t = t_next
    wall = time.perf_counter() - wall0
    pm = np.asarray(proc_ms)
    return BenchmarkResult(
        config_hash=cfg_hash, sim_mode="bypass", track_id=track_id, seed=seed, duration_s=round(t, 3),
        distance_to_first_exit_m=round(first_exit_d if first_exit_d is not None else odo, 3),
        distance_total_m=round(odo, 3), laps=laps, exits=exits, first_exit_t=first_exit_t,
        max_abs_cte=round(float(np.max(ctes)), 4) if ctes else 0.0,
        mean_abs_cte=round(float(np.mean(ctes)), 4) if ctes else 0.0, lap_times=lap_times,
        proc_ms_p50=round(float(np.percentile(pm, 50)), 4), proc_ms_p95=round(float(np.percentile(pm, 95)), 4),
        fps=round(frames / max(t, 1e-9), 2), holdout=track.holdout, lane_w_m=round(car.lane_w_m, 4),
        mean_speed_mps=round(odo / max(t, 1e-9), 3), realtime_factor=round(t / max(wall, 1e-9), 1),
        car={k: (round(v, 4) if isinstance(v, float) else v) for k, v in asdict(car).items() if k != "speed_curve"})


def aggregate(results: list[BenchmarkResult]) -> dict:
    train = [r for r in results if not r.holdout]
    hold = [r for r in results if r.holdout]
    p10 = lambda rs: round(float(np.percentile([r.distance_to_first_exit_m for r in rs], 10)), 3) if rs else None
    return {
        "config_hash": results[0].config_hash if results else "",
        "runs": len(results),
        "p10_distance_to_first_exit": p10(train),
        "total_exits": int(sum(r.exits for r in train)),
        "holdout_p10": p10(hold),
        "holdout_exits": int(sum(r.exits for r in hold)),
        "bypass_vs_full_gap": None,   # S8 (needs the full render mode)
        "mean_speed_mps": round(float(np.mean([r.mean_speed_mps for r in results])), 3) if results else 0.0,
        "laps": int(sum(r.laps for r in results)),
        "realtime_factor_min": min((r.realtime_factor for r in results), default=0.0),
        "proc_ms_p95_max": max((r.proc_ms_p95 for r in results), default=0.0),
        "per_track": {tid: {"exits": int(sum(r.exits for r in results if r.track_id == tid)),
                            "p10": p10([r for r in results if r.track_id == tid])}
                      for tid in dict.fromkeys(r.track_id for r in results)},
    }


def run_benchmark(tracks: list[str], seeds: list[int], pd_cfg: PDImageConfig | None = None, *,
                  duration_s: float = 60.0, randomize: bool = True, noise: bool = True,
                  out: Path | None = None) -> tuple[list[BenchmarkResult], dict]:
    pd_cfg = pd_cfg or PDImageConfig()
    h = config_hash(pd_cfg, f"{randomize}{noise}")
    det_cfg = DetectorConfig.from_yaml()
    nm = NoiseModel.load() if noise else None
    results = [run_one(tid, s, pd_cfg, duration_s=duration_s, randomize=randomize, noise=noise,
                       det_cfg=det_cfg, noise_model=nm, cfg_hash=h) for tid in tracks for s in seeds]
    agg = aggregate(results)
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        for r in results:
            (out / f"{r.track_id}_s{r.seed}.json").write_text(r.to_json(), encoding="utf-8")
        (out / "aggregate.json").write_text(json.dumps(agg, indent=2), encoding="utf-8")
    return results, agg


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Bypass-mode benchmark of the PD controller")
    ap.add_argument("--tracks", nargs="+", default=list(track_gen.ALL))
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--duration", type=float, default=60.0)
    ap.add_argument("--pd-config", type=Path)
    ap.add_argument("--no-randomize", action="store_true")
    ap.add_argument("--no-noise", action="store_true")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    pd_cfg = PDImageConfig.from_yaml(a.pd_config) if a.pd_config else PDImageConfig()
    out = a.out or Path("data/bench") / config_hash(pd_cfg, f"{not a.no_randomize}{not a.no_noise}")
    t0 = time.perf_counter()
    results, agg = run_benchmark(a.tracks, list(range(a.seeds)), pd_cfg, duration_s=a.duration,
                                 randomize=not a.no_randomize, noise=not a.no_noise, out=out)
    wall = time.perf_counter() - t0
    print(f"{'track':<10}{'seed':>5}{'exits':>6}{'laps':>5}{'d_first':>9}{'dist':>8}{'v':>6}{'maxcte':>8}{'xRT':>7}")
    for r in results:
        print(f"{r.track_id:<10}{r.seed:>5}{r.exits:>6}{r.laps:>5}{r.distance_to_first_exit_m:>9.1f}"
              f"{r.distance_total_m:>8.1f}{r.mean_speed_mps:>6.2f}{r.max_abs_cte:>8.3f}{r.realtime_factor:>7.0f}")
    sim_s = sum(r.duration_s for r in results)
    print(json.dumps({k: v for k, v in agg.items() if k != "per_track"}, indent=None))
    print(f"{len(results)} runs, {sim_s:.0f} sim s in {wall:.1f} s wall = {sim_s / wall:.0f}x real time -> {out}")


if __name__ == "__main__":
    main()
