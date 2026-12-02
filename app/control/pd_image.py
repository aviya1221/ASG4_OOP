"""Image-space PD controller (stage 3a): LaneState -> wheel % / speed %.

Steering: u = kp * e_near + kd * d(e_near)/dt + kf * e_far, where e_near is the
filter's lateral error at the near row and e_far is the centre's offset from the
camera column at the far row, both in lane widths at that row (perspective makes
"px / lane width" a stand-in for metres). e_far is the feedforward: it sees the
bend before the near error does. wheel = 50 + 50 * steer_gain * u, clipped to
the configured deflection after deadzone compensation; + error (centre to the right) -> wheel > 50 (right).

Speed: v_max, reduced by the bend ahead (|curvature| and |e_far - e_near|) and
by the near error, then scaled by the confidence governor. Forward only: speed
is never negative, and with no lane estimate the car stops with the wheel straight.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, replace
from pathlib import Path

import numpy as np
import yaml

from app.vision.lane_state import LaneState


@dataclass(frozen=True)
class PDImageConfig:
    kp: float = 0.5               # per lane width of near error (defaults are untuned: S6/S9 tune them)
    kd: float = 0.05              # per lane width per second
    kf: float = 0.3               # per lane width of far offset (feedforward)
    steer_gain: float = 1.0       # overall scale on u
    steer_deadzone: float = 3.0   # wheel %, actuator deadzone to compensate (car.yaml nominal; S13 measures it)
    max_wheel_deflection: float = 50.0  # wheel % around 50
    d_tau: float = 0.08           # s, low-pass on the derivative term
    v_max: float = 60.0           # speed %
    v_min: float = 20.0           # speed % while the lane is trusted
    k_curv: float = 1.5           # slow-down per unit |curvature * lane width|
    k_bend: float = 1.0           # slow-down per lane width of |e_far - e_near|
    k_err: float = 0.8            # slow-down per lane width of |e_near|
    conf_full: float = 0.5        # confidence at and above which there is no governor
    conf_stop: float = 0.05       # confidence at and below which the car stops

    @classmethod
    def from_yaml(cls, path: Path | str) -> "PDImageConfig":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        if "pd" in data or "pp" in data:   # a combined file (tuned.yaml): this section, or defaults
            data = data.get("pd") or {}
        names = {f.name for f in fields(cls)}
        unknown = set(data) - names
        if unknown:
            raise ValueError(f"unknown PD config keys: {sorted(unknown)}")
        return replace(cls(), **{k: float(v) for k, v in data.items()})


DZ_RAMP = 0.5   # wheel %: the deadzone offset ramps in over this band, so tiny commands do not chatter


def compensate_deadzone(dw: float, dz: float) -> float:
    """Wheel deflection (% around 50) that makes an actuator with a `dz` deadzone turn the
    wheels by what `dw` asks for. The car maps |d| <= dz to 0 and (|d| - dz) / (50 - dz) of
    full lock above it (app/sim/vehicle.py), so the inverse is dz + |dw| (50 - dz) / 50.
    Before S9 small commands were zeroed instead, which added to the deadzone."""
    if dz <= 0.0 or dw == 0.0:
        return dw
    mag = abs(dw)
    return float(np.sign(dw) * (dz * min(mag / DZ_RAMP, 1.0) + mag * (50.0 - dz) / 50.0))


@dataclass(frozen=True)
class Command:
    wheel: float                  # 0..100, 50 = straight
    speed: float                  # 0..100, forward only
    u: float = 0.0                # raw steering demand before clipping
    e_near: float = 0.0
    e_far: float = 0.0


class PDImageController:
    def __init__(self, cfg: PDImageConfig | None = None, *, near_row: float = 335.0,
                 far_row: float = 245.0, vp_y: float = 179.3, cam_x: float = 320.0):
        """Geometry (proc px) comes from the detector config; see `for_detector`."""
        self.cfg = cfg or PDImageConfig()
        self.far_row = far_row
        self.cam_x = cam_x
        # lane width grows linearly below the vanishing row, so w(far) = w(near) * far_scale
        self.far_scale = (far_row - vp_y) / max(near_row - vp_y, 1.0)
        self.reset()

    @classmethod
    def for_detector(cls, det_cfg, cfg: PDImageConfig | None = None) -> "PDImageController":
        return cls(cfg, near_row=det_cfg.near_row, far_row=det_cfg.far_row,
                   vp_y=det_cfg.vp_y, cam_x=det_cfg.cam_x)

    def reset(self) -> None:
        self._prev_e: float | None = None
        self._prev_t = 0.0
        self._de = 0.0

    def step(self, s: LaneState | None, t: float) -> Command:
        c = self.cfg
        if s is None:
            self.reset()
            return Command(50.0, 0.0)
        e = float(s.lateral_err)
        w_far = max(s.lane_width * self.far_scale, 1.0)
        e_far = (s.center_x(self.far_row) - self.cam_x) / w_far
        if self._prev_e is not None and t > self._prev_t:
            dt = t - self._prev_t
            a = dt / (c.d_tau + dt)
            self._de += a * ((e - self._prev_e) / dt - self._de)
        self._prev_e, self._prev_t = e, t

        u = c.steer_gain * (c.kp * e + c.kd * self._de + c.kf * e_far)
        wheel = float(np.clip(50.0 + compensate_deadzone(50.0 * u, c.steer_deadzone),
                              50.0 - c.max_wheel_deflection, 50.0 + c.max_wheel_deflection))

        kap = float(np.max(np.abs(s.curvature_ahead))) if len(s.curvature_ahead) else 0.0
        slow = 1.0 + c.k_curv * kap + c.k_bend * abs(e_far - e) + c.k_err * abs(e)
        v = c.v_min + (c.v_max - c.v_min) / slow
        gov = float(np.clip((s.confidence - c.conf_stop) / max(c.conf_full - c.conf_stop, 1e-6), 0.0, 1.0))
        speed = float(np.clip(v * gov, 0.0, 100.0))
        return Command(wheel, speed, float(u), e, float(e_far))
