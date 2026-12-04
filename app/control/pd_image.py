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

Latency compensation (S14c, `lat_comp` = 1 with a `CommandHistory` attached): the centre line is
moved from the image to the ground in lane widths with the camera (a row's distance is f / w(y),
the lane width in px there; its lateral offset is (x - cam_x) / w(y)), into the rear-axle pose
predicted for when the command lands (replay of the commands sent in the last latency_s), and
e_near / e_far are read there at the same distances ahead. With the car at rest they equal the
uncompensated values.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, replace
from pathlib import Path

import numpy as np
import yaml

from app.control.latency_comp import to_predicted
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
    lat_comp: float = 0.0         # S14c: > 0 = errors read at the predicted pose (needs self.history);
                                  # the value is the share of latency_s predicted (1 = all of it)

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
        self.near_row = near_row
        self.cam_x = cam_x
        # lane width grows linearly below the vanishing row, so w(far) = w(near) * far_scale
        self.far_scale = (far_row - vp_y) / max(near_row - vp_y, 1.0)
        self.history = None        # S14c CommandHistory, shared with the selector (it pushes)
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
        if c.lat_comp and self.history is not None:
            e, e_far = self.predicted_errors(s, t, e, e_far)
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

    def predicted_errors(self, s: LaneState, t: float, e: float, e_far: float) -> tuple[float, float]:
        """(e_near, e_far) at the pose predicted for when the command lands (see the module doc).
        The camera (focal length, true horizon) comes from the history's model."""
        m = self.history.m
        pr = self.history.predict(t, self.cfg.lat_comp)
        if pr.x == 0.0 and pr.y == 0.0 and pr.theta == 0.0:
            return e, e_far
        dz, dx, dth = pr.x / m.lane_w_m, pr.y / m.lane_w_m, pr.theta
        vp, f = m.vp_y, m.f_px(2.0 * self.cam_x)
        span = max(self.near_row - vp, 1.0)
        w_near = max(float(s.lane_width), 1.0)
        top = max(vp + 10.0, self.far_row - 40.0)
        ys = np.linspace(top, self.near_row, 24)
        w = w_near * (ys - vp) / span
        cfw = m.cam_forward_m / m.lane_w_m
        Z = f / w + cfw
        X = (np.polyval(s.center_poly, ys) - self.cam_x) / w
        Xp, Zp = to_predicted(X, Z, dx, dz, dth)
        o = np.argsort(Zp)
        Xp, Zp = Xp[o], Zp[o]
        w_far_true = w_near * (self.far_row - vp) / span
        z_near, z_far = f / w_near + cfw, f / max(w_far_true, 1.0) + cfw
        e_p = float(np.interp(z_near, Zp, Xp))
        # e_far keeps PD's normalisation (lane width at the far row from the detector's vp_y)
        xf = float(np.interp(z_far, Zp, Xp)) * w_far_true / max(w_near * self.far_scale, 1.0)
        return e_p, xf
