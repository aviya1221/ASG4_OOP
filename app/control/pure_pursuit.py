"""Pure Pursuit on the BEV lane state (stage 3b): LaneState(space="bev") -> wheel % / speed %.

Units are BEV units: LANE WIDTHS until the physical lane width is measured
(S13). Defaults below are car.yaml's guesses divided by its lane_w_m 0.35 m.

Steering: the goal point is where the centre polynomial X(Z) crosses a circle
of radius L_d = L0 + k_v * v around the rear axle (the camera sits `cam_forward`
ahead of it). The arc through it has curvature gamma = 2 X_g / L_d^2, and the
bicycle model gives the front wheel angle delta = atan(wheelbase * gamma);
wheel = 50 + 50 * steer_gain * delta / max_steer, clipped. + = right.

Latency (`latency_s`, 0 by default; S14 measures it): the path is moved into
the pose the car will have when the command lands, by driving the last
commanded arc for latency_s at the current speed estimate.

Speed: the curvature samples ahead give v_curve = sqrt(a_lat_max / |kappa|);
with no brakes the car can only coast down at a_coast, so a bend at distance d
allows v = sqrt(v_curve^2 + 2 a_coast d) now. The minimum over the samples,
capped at v_max and slowed by the lateral error, is mapped back to speed %
through the speed curve, then the confidence governor scales it (as in PD).
Forward only; no state -> wheel 50, speed 0.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, fields, replace
from pathlib import Path

import numpy as np
import yaml

from app.control.pd_image import Command
from app.vision.lane_state import LaneState

LANE_M = 0.35   # car.yaml lane_w_m nominal, only used to write the defaults below


@dataclass(frozen=True)
class PurePursuitConfig:
    # tuned (S9, <= 8 with the speed governor ones)
    L0: float = 1.8               # lane widths from the rear axle; the camera sees Z 0.44-2.7 ahead of
                                  # itself (hfov 120 guess) = 1.3-3.6 from the axle, so the goal stays on the mat
    k_v: float = 0.08             # s, look-ahead per (lane width / s) of speed
    a_lat_max: float = 1.5 / LANE_M   # lane widths / s^2
    v_max: float = 60.0           # speed %
    steer_gain: float = 1.0
    k_err: float = 0.8            # slow-down per lane width of |lateral error|
    conf_full: float = 0.5        # confidence at and above which there is no governor
    conf_stop: float = 0.05       # confidence at and below which the car stops
    # fixed from measurement or physics (car.yaml guesses until S13)
    wheelbase: float = 0.26 / LANE_M
    cam_forward: float = 0.30 / LANE_M   # camera ahead of the rear axle
    max_steer_deg: float = 25.0   # front wheel angle at wheel 0 / 100
    max_wheel_deflection: float = 50.0
    steer_deadzone: float = 0.0   # |wheel - 50| below this -> 50
    latency_s: float = 0.0
    a_coast: float = 1.2 / LANE_M  # lane widths / s^2, deceleration with no throttle
    L_max: float = 3.0            # lane widths, never aim further than the camera sees
    # speed % -> lane widths / s (car.yaml speed_curve / 0.35); below the first moving point the car stalls
    speed_curve: tuple = ((15.0, 0.0), (25.0, 0.6 / LANE_M), (50.0, 1.6 / LANE_M),
                          (75.0, 2.6 / LANE_M), (100.0, 3.5 / LANE_M))

    @classmethod
    def from_yaml(cls, path: Path | str) -> "PurePursuitConfig":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        names = {f.name for f in fields(cls)}
        unknown = set(data) - names
        if unknown:
            raise ValueError(f"unknown Pure Pursuit config keys: {sorted(unknown)}")
        kw = {k: (tuple(tuple(map(float, p)) for p in v) if k == "speed_curve" else float(v))
              for k, v in data.items()}
        return replace(cls(), **kw)


class PurePursuit:
    def __init__(self, cfg: PurePursuitConfig | None = None, z_samples: np.ndarray | None = None):
        """`z_samples`: forward distances from the CAMERA (BEV units) of the near, mid and far
        rows, i.e. where LaneState.curvature_ahead was sampled (see BevProjector)."""
        self.cfg = cfg or PurePursuitConfig()
        c = self.cfg
        pts = np.array(c.speed_curve, float)
        self._pct, self._vel = pts[:, 0], pts[:, 1]
        self.z_samples = np.asarray(z_samples if z_samples is not None else (0.45, 0.65, 1.15), float)
        self._max_steer = math.radians(c.max_steer_deg)
        self.reset()

    def reset(self) -> None:
        self._gamma = 0.0      # last commanded curvature
        self._speed = 0.0      # last commanded speed %

    # ---------- speed curve ----------
    def speed_of(self, pct: float) -> float:
        return float(np.interp(pct, self._pct, self._vel, left=0.0))

    def pct_of(self, v: float) -> float:
        if v <= 0.0:
            return 0.0
        return float(np.interp(v, self._vel, self._pct))

    # ---------- geometry ----------
    def _path(self, s: LaneState, v: float) -> tuple[np.ndarray, np.ndarray]:
        """Centre line sampled ahead, in the rear-axle frame at the moment the command lands."""
        c = self.cfg
        z = np.linspace(0.0, c.L_max + 1.0, 60)
        X = np.polyval(s.center_poly, z)
        Z = z + c.cam_forward
        if c.latency_s > 0.0 and v > 0.0:
            d = v * c.latency_s
            g = self._gamma
            if abs(g) < 1e-6:
                dx, dz, dpsi = 0.0, d, 0.0
            else:
                dpsi = g * d
                dx, dz = (1.0 - math.cos(dpsi)) / g, math.sin(dpsi) / g
            ca, sa = math.cos(dpsi), math.sin(dpsi)
            X, Z = X - dx, Z - dz
            X, Z = ca * X - sa * Z, sa * X + ca * Z   # rotate by -dpsi (heading turned right by dpsi)
        return X, Z

    def goal(self, s: LaneState, v: float) -> tuple[float, float, float]:
        """Goal point (X, Z) in the rear-axle frame and the look-ahead used."""
        c = self.cfg
        L = float(np.clip(c.L0 + c.k_v * v, 0.3, c.L_max))
        X, Z = self._path(s, v)
        r = np.hypot(X, Z)
        ahead = (Z > 0) & (r >= L)
        if not ahead.any():
            i = len(r) - 1
            return float(X[i]), float(Z[i]), float(r[i])
        i = int(np.argmax(ahead))
        if i > 0 and r[i] > r[i - 1]:
            a = (L - r[i - 1]) / (r[i] - r[i - 1])
            return float(X[i - 1] + a * (X[i] - X[i - 1])), float(Z[i - 1] + a * (Z[i] - Z[i - 1])), L
        return float(X[i]), float(Z[i]), float(r[i])

    # ---------- control ----------
    def step(self, s: LaneState | None, t: float) -> Command:
        c = self.cfg
        if s is None:
            self.reset()
            return Command(50.0, 0.0)
        if s.space != "bev":
            raise ValueError("PurePursuit needs a BEV LaneState (space='bev')")
        v_now = self.speed_of(self._speed)
        gx, gz, L = self.goal(s, v_now)
        gamma = 2.0 * gx / max(gx * gx + gz * gz, 1e-6)
        delta = math.atan(c.wheelbase * gamma)
        u = c.steer_gain * delta / self._max_steer
        dw = 50.0 * u
        if abs(dw) < c.steer_deadzone:
            dw = 0.0
        wheel = float(np.clip(50.0 + dw, 50.0 - c.max_wheel_deflection, 50.0 + c.max_wheel_deflection))

        # speed: curvature limit with coast-down, lateral-error slow-down, confidence governor
        v_cap = self.speed_of(c.v_max)
        kap = np.abs(np.asarray(s.curvature_ahead, float)) / max(s.lane_width, 1e-6)
        n = min(len(kap), len(self.z_samples))
        if n:
            d = np.maximum(self.z_samples[:n] + c.cam_forward - v_now * c.latency_s, 0.0)
            v_curve = np.sqrt(c.a_lat_max / np.maximum(kap[:n], 1e-6))
            v_cap = min(v_cap, float(np.min(np.sqrt(v_curve ** 2 + 2.0 * c.a_coast * d))))
        v = v_cap / (1.0 + c.k_err * abs(s.lateral_err))
        gov = float(np.clip((s.confidence - c.conf_stop) / max(c.conf_full - c.conf_stop, 1e-6), 0.0, 1.0))
        speed = float(np.clip(self.pct_of(v) * gov, 0.0, 100.0))

        self._gamma = math.tan((wheel - 50.0) / 50.0 * self._max_steer) / c.wheelbase
        self._speed = speed
        return Command(wheel, speed, float(u), float(s.lateral_err), float(gx))
