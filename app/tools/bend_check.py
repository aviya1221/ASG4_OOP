"""Steering radius vs. tight bends, without perception (S14).

    python -m app.tools.bend_check [--tracks m_tight m_uturn m_hairpin m_oval] [--speeds 25 40 58 80 100]
        [--latencies 0 0.18 0.22] [--offsets 0 0.01] [--seeds 4] [--car real] [--duration 30]

An oracle driver (true pose, known track, no detector, no noise) runs Pure Pursuit on the centre
line, optionally shifted `offset` m to the OUTSIDE of each bend (sign of the local curvature), at a
constant speed %, through the car model's latency FIFO. With latency it predicts its pose by
replaying the commands still in flight (the best a latency compensator can do with a perfect
model). So the table is an upper bound: if the oracle leaves the road, no controller on this car
can follow that bend at that speed; the gap to the real controllers is perception + tuning.

Columns: exits in `duration` s per run (mean over seeds = randomised cars from the profile's
ranges), share of runs with no exit, worst |CTE| (m), and the car's R_min range.
"""
from __future__ import annotations

import argparse
import math
from dataclasses import replace

import numpy as np

from app.sim import track_gen
from app.sim.referee import Referee
from app.sim.vehicle import CarParams, Vehicle, car_yaml_path

SUBSTEP_S = 0.01
FRAME_S = 0.04


def _predict(veh: Vehicle) -> tuple[float, float, float]:
    """Pose when a command sent now lands: integrate the in-flight commands (perfect model)."""
    p = veh.p
    x, y, psi, v, delta, t = veh.x, veh.y, veh.psi, veh.v, veh.delta, veh.t
    target, v_t = veh._target
    q = list(veh._queue)
    t_end = t + p.latency_s
    while t < t_end - 1e-9:
        dt = min(SUBSTEP_S, t_end - t)
        while q and q[0][0] <= t + dt:
            _, w, s = q.pop(0)
            target, v_t = p.steer_rad(w), p.speed_mps(s)
        rate = math.radians(p.steer_rate_dps) * dt
        delta += min(max(target - delta, -rate), rate)
        v = v + min((v_t - v) * dt / max(p.tau_v_s, dt), p.a_max * dt) if v_t > v else max(v_t, v - p.a_coast * dt)
        psi -= v * math.tan(delta) / p.wheelbase_m * dt
        x += v * math.cos(psi) * dt
        y += v * math.sin(psi) * dt
        t += dt
    return x, y, psi


def wheel_for(p: CarParams, delta: float) -> float:
    """Inverse of CarParams.steer_rad (deadzone + bias), clipped to 0..100."""
    d = math.degrees(delta) - p.steer_bias_deg
    mag = min(abs(d) / p.max_steer_deg, 1.0)
    if mag == 0.0:
        return 50.0
    return 50.0 + math.copysign(p.steer_deadzone + mag * (50.0 - p.steer_deadzone), d)


def run(track_id: str, car: CarParams, speed: float, offset: float, duration: float, compensate: bool = True) -> dict:
    tr = track_gen.get_track(track_id, car.lane_w_m)
    tr.obstacles = ()
    x, y, psi = tr.pose_at(0.0)
    veh = Vehicle(car, x, y, psi)
    ref = Referee(tr, veh)
    t, hint = 0.0, ref.hint
    max_cte = 0.0
    while t < duration:
        px, py, ppsi = _predict(veh) if (compensate and car.latency_s > 0) else (veh.x, veh.y, veh.psi)
        hint, s, _ = tr.project(np.array([px, py]), hint, window=80)
        ld = max(0.06, 0.5 * car.r_min_m)
        i = (hint + int(ld / track_gen.DS)) % tr.n
        # outside of the bend at the goal: kappa > 0 (left) -> outside is right (+)
        k_loc = tr.kappa[(hint + np.arange(0, int(2 * ld / track_gen.DS))) % tr.n]
        k_sign = float(np.sign(k_loc[np.argmax(np.abs(k_loc))]))
        goal = tr.xy[i] + offset * k_sign * tr.right[i]
        dx, dy = goal[0] - px, goal[1] - py
        c, sn = math.cos(ppsi), math.sin(ppsi)
        fwd, right = dx * c + dy * sn, dx * sn - dy * c
        gamma = 2.0 * right / max(fwd * fwd + right * right, 1e-6)
        veh.command(t, wheel_for(car, math.atan(car.wheelbase_m * gamma)), speed)
        t_next = min(t + FRAME_S, duration)
        moved = 0.0
        while veh.t < t_next - 1e-9:
            dt = min(SUBSTEP_S, t_next - veh.t)
            veh.step(dt)
            moved += abs(veh.v) * dt
        ref.update(moved)
        max_cte = max(max_cte, abs(ref.cte))
        t = t_next
    return {"exits": ref.exits, "dist": ref.odo, "max_cte": max_cte}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tracks", nargs="+", default=["m_tight", "m_uturn", "m_hairpin", "m_oval"])
    ap.add_argument("--speeds", nargs="+", type=float, default=[25, 40, 58, 80, 100])
    ap.add_argument("--latencies", nargs="+", type=float, default=[0.0, 0.18, 0.22])
    ap.add_argument("--offsets", nargs="+", type=float, default=[0.0, 0.01])
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--car", default="real")
    ap.add_argument("--duration", type=float, default=30.0)
    ap.add_argument("--no-comp", action="store_true", help="no pose prediction (raw latency)")
    a = ap.parse_args(argv)
    cars = [CarParams.from_yaml(car_yaml_path(a.car), rng=np.random.default_rng(s)) for s in range(a.seeds)]
    rmins = [c.r_min_m for c in cars]
    print(f"car {a.car}: R_min {min(rmins):.3f}-{max(rmins):.3f} m over {a.seeds} draws; "
          f"tightest bends: " + ", ".join(f"{t} {1 / np.abs(track_gen.get_track(t, 0.05).kappa).max():.3f}" for t in a.tracks))
    print(f"{'track':<10}{'lat':>6}{'off':>6}{'speed':>7}{'v m/s':>7}{'exits':>7}{'clean':>7}{'maxcte':>8}")
    for tid in a.tracks:
        for lat in a.latencies:
            for off in a.offsets:
                for sp in a.speeds:
                    rs = [run(tid, replace(c, latency_s=lat), sp, off, a.duration, not a.no_comp) for c in cars]
                    print(f"{tid:<10}{lat:>6.2f}{off:>6.3f}{sp:>7.0f}{cars[0].speed_mps(sp):>7.2f}"
                          f"{np.mean([r['exits'] for r in rs]):>7.1f}{sum(r['exits'] == 0 for r in rs):>4d}/{len(rs):<2d}"
                          f"{max(r['max_cte'] for r in rs):>8.3f}", flush=True)


if __name__ == "__main__":
    main()
