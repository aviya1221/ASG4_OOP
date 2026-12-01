"""Alpha-beta filter over detector output, with confidence (stage 3a).

State: x of the road centre at the near, mid and far rows (an exact, linear
stand-in for the degree-2 centre polynomial) plus their velocities in px/s,
and the lane width at the near row. Per frame (timestamps are per frame: the
videos are variable frame rate):
- predict with the elapsed dt;
- gate: a measurement that jumps more than `gate` lane widths from the
  prediction is rejected, unless `max_rejects` arrive in a row (then the filter
  re-locks onto the new measurement);
- correct with alpha/beta scaled by the measurement confidence;
- with no accepted measurement, coast on the prediction and decay confidence
  with time constant `conf_tau`; past `hold_s` without a measurement, velocity
  is zeroed so the estimate is held rather than extrapolated.

`prior(t)` gives the predicted centre polynomial for the detector's next frame.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.vision.lane_detector import Detection, DetectorConfig
from app.vision.lane_state import LaneState, describe_poly


@dataclass(frozen=True)
class FilterConfig:
    alpha: float = 0.6
    beta: float = 0.15
    gate: float = 0.4          # lane widths, max |residual| over the three rows
    max_rejects: int = 3
    conf_tau: float = 0.4      # s
    hold_s: float = 0.5        # s without measurement before velocity is dropped
    width_alpha: float = 0.3
    conf_alpha: float = 0.4
    max_dt: float = 0.5


class LaneFilter:
    def __init__(self, det_cfg: DetectorConfig, cfg: FilterConfig | None = None):
        self.dc = det_cfg
        self.cfg = cfg or FilterConfig()
        self.ys = np.array([det_cfg.near_row, det_cfg.mid_row, det_cfg.far_row], float)
        self.reset()

    def reset(self) -> None:
        self.x: np.ndarray | None = None
        self.v = np.zeros(3)
        self.width = 0.0
        self.conf = 0.0
        self.t = 0.0
        self.since_meas = 0.0
        self.rejects = 0
        self.last: LaneState | None = None

    @property
    def ready(self) -> bool:
        return self.x is not None

    def _poly(self, x: np.ndarray) -> np.ndarray:
        return np.polyfit(self.ys, x, 2)

    def prior(self, t: float) -> np.ndarray | None:
        if self.x is None:
            return None
        dt = float(np.clip(t - self.t, 0.0, self.cfg.max_dt))
        return self._poly(self.x + self.v * dt)

    def update(self, meas: Detection | LaneState | None, t: float) -> LaneState | None:
        state = meas.state if isinstance(meas, Detection) else meas
        c = self.cfg
        if self.x is None:
            if state is None:
                return None
            self.x = np.polyval(state.center_poly, self.ys)
            self.v[:] = 0.0
            self.width, self.conf, self.t = state.lane_width, state.confidence, t
            self.since_meas, self.rejects = 0.0, 0
            return self._emit(state, state.fallback_tier)

        dt = float(np.clip(t - self.t, 1e-3, c.max_dt))
        self.t = t
        x_pred = self.x + self.v * dt
        accepted = False
        if state is not None:
            z = np.polyval(state.center_poly, self.ys)
            r = z - x_pred
            jump = np.max(np.abs(r)) / max(self.width, 1.0)
            if jump > c.gate and self.rejects < c.max_rejects - 1:
                self.rejects += 1
            elif jump > c.gate:                   # persistent: re-lock onto the measurement
                self.x, self.v[:] = z, 0.0
                self.rejects, accepted = 0, True
            else:
                k = float(np.clip(state.confidence / 0.5, 0.3, 1.0))
                self.x = x_pred + c.alpha * k * r
                self.v = self.v + c.beta * k * r / dt
                self.rejects, accepted = 0, True
        if accepted:
            self.width += c.width_alpha * (state.lane_width - self.width)
            self.conf += c.conf_alpha * (state.confidence - self.conf)
            self.since_meas = 0.0
            return self._emit(state, state.fallback_tier)
        self.x = x_pred
        self.since_meas += dt
        if self.since_meas > c.hold_s:
            self.v[:] = 0.0
        self.conf *= float(np.exp(-dt / c.conf_tau))
        return self._emit(None, 3)

    def _emit(self, state: LaneState | None, tier: int) -> LaneState:
        dc = self.dc
        poly = self._poly(self.x)
        a = self.width / max(dc.near_row - dc.vp_y, 1.0)
        w_at = lambda y: a * (np.asarray(y, float) - dc.vp_y)  # noqa: E731
        lat, head, kap = describe_poly(poly, dc.near_row, dc.mid_row, dc.far_row, dc.cam_x,
                                       self.width, w_at)
        self.last = LaneState(
            t=self.t, center_poly=poly,
            left_poly=state.left_poly if state else None,
            right_poly=state.right_poly if state else None,
            lane_width=self.width, lateral_err=lat, heading_err=head, curvature_ahead=kap,
            visible=state.visible if state else (False, False, False),
            fallback_tier=tier, confidence=float(np.clip(self.conf, 0.0, 1.0)),
        )
        return self.last
