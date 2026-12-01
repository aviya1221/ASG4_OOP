"""Bird's-eye-view lane geometry over the image-space detector (stage 3b).

The detector stays in image space; this layer maps its output to the ground
plane through `CameraModel` and returns a `LaneState` with `space="bev"`:
polynomials X(Z) in BEV units (lane widths until the physical width is known),
X to the right of the camera, Z forward.

- `BevProjector.from_detection(det)`: robust fit of the detector's raw centre
  points in BEV (same consensus fit as the image path, same inlier tolerance
  in lane widths). Used by the ground-truth check and the sanity check.
- `BevProjector.from_state(state)`: converts the FILTERED image state (sampled
  at the scan rows) to BEV, which is what the Pure Pursuit controller drives on:
  the filter's hold / coast behaviour carries over unchanged.
- `sanity_check(det)`: are the lines the detector saw parallel in BEV, a
  constant distance apart along Z and about one lane width apart? This is what
  a wrong pitch, a wrong width model or a bad detection breaks. Frames with
  fewer than two usable lines are "untestable" (None), not failures.

Sign conventions match the image `LaneState`: lateral_err + = road centre to the
right, heading_err + = the centre line bends right going forward, curvature +
= bending right; curvature_ahead is curvature * lane width (dimensionless).
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from app.vision.camera_model import CameraModel
from app.vision.lane_detector import Detection, DetectorConfig, OFFSETS, fit_degree, robust_polyfit
from app.vision.lane_state import LaneState


@dataclass(frozen=True)
class SanityConfig:
    min_pts: int = 3            # points per line to use it
    min_overlap: float = 0.5    # lane widths of common Z range two lines need
    max_angle: float = 0.15     # rad, heading difference between two lines (parallel)
    max_width_change: float = 0.2   # |sep(far) - sep(near)| / expected separation (constant width)
    max_width_err: float = 0.3      # |mean sep - expected| / expected (about one lane apart)


@dataclass(frozen=True)
class Sanity:
    ok: bool | None             # None: fewer than two usable lines, not testable
    angle: float = 0.0          # worst pair, rad
    width_change: float = 0.0   # worst pair, fraction
    width_err: float = 0.0      # worst pair, fraction


def _poly_stats(p: np.ndarray, z: float) -> tuple[float, float, float]:
    d1 = np.polyder(p)
    d2 = np.polyder(d1)
    s = float(np.polyval(d1, z))
    k = float(np.polyval(d2, z)) / (1.0 + s * s) ** 1.5 if len(d2) else 0.0
    return float(np.polyval(p, z)), s, k


class BevProjector:
    def __init__(self, det_cfg: DetectorConfig, cam: CameraModel | None = None,
                 per_frame_pitch: bool = True, sanity: SanityConfig | None = None,
                 pitch_alpha: float = 0.3):
        self.dc = det_cfg
        self.cam = cam or CameraModel.from_detector(det_cfg)
        self.per_frame_pitch = per_frame_pitch
        self.pitch_alpha = pitch_alpha
        self._wm: np.ndarray | None = None      # smoothed width model (a, y0) for filtered states
        self.sc = sanity or SanityConfig()
        c = det_cfg
        self.sample_rows = np.linspace(c.scan_bottom * c.proc_h, c.scan_top * c.proc_h, 8)
        self.rows3 = np.array([c.near_row, c.mid_row, c.far_row], float)

    def camera_for(self, det: Detection | None) -> CameraModel:
        """The camera this one frame implies (its own width model), or the nominal one."""
        if self.per_frame_pitch and det is not None and det.width_model[0] > 0:
            return self.cam.with_width_model(*det.width_model)
        return self.cam

    def reset(self) -> None:
        self._wm = None

    def tracked_camera(self, det: Detection | None) -> CameraModel:
        """Camera for the filtered state: the per-frame width model smoothed with the same
        kind of exponential average the filter uses, so pitch does not jump frame to frame."""
        if not self.per_frame_pitch:
            return self.cam
        if det is not None and det.width_model[0] > 0:
            wm = np.array(det.width_model, float)
            self._wm = wm if self._wm is None else self._wm + self.pitch_alpha * (wm - self._wm)
        return self.cam if self._wm is None else self.cam.with_width_model(*self._wm)

    # ---------- LaneState in BEV ----------
    def _describe(self, img: LaneState, cam: CameraModel, cpoly, lpoly, rpoly) -> LaneState:
        z3 = cam.z_of_row(self.rows3)
        W = cam.lane_width
        x0, s0, _ = _poly_stats(cpoly, z3[0])
        kap = np.array([_poly_stats(cpoly, z)[2] * W for z in z3])
        return replace(img, center_poly=cpoly, left_poly=lpoly, right_poly=rpoly, lane_width=W,
                       lateral_err=x0 / W, heading_err=float(np.arctan(s0)), curvature_ahead=kap,
                       space="bev")

    def _fit_line(self, y, x, cam: CameraModel, deg: int) -> np.ndarray:
        X, Z = cam.to_ground(x, y)
        return np.polyfit(Z, X, deg)

    def from_state(self, state: LaneState | None, det: Detection | None = None) -> LaneState | None:
        """Filtered image-space state -> BEV state (polys re-fitted through the ground plane)."""
        if state is None:
            return None
        if state.space == "bev":
            return state
        cam = self.tracked_camera(det)
        y = self.sample_rows
        cpoly = self._fit_line(y, np.polyval(state.center_poly, y), cam, 2)
        edges = [self._fit_line(y, np.polyval(p, y), cam, min(2, len(p) - 1)) if p is not None else None
                 for p in (state.left_poly, state.right_poly)]
        return self._describe(state, cam, cpoly, *edges)

    def from_detection(self, det: Detection) -> LaneState | None:
        """Raw detector points -> BEV state, robust fit in the ground plane."""
        if det.state is None or len(det.center_pts) == 0:
            return None
        cam = self.camera_for(det)
        y, x, wt = det.center_pts.T
        X, Z = cam.to_ground(x, y)
        deg = fit_degree(y)
        W = cam.lane_width
        if deg < 0:   # too little: a line parallel to the heading (the image fallback aims at the VP)
            cpoly = np.array([0.0, float(np.average(X, weights=wt))])
        else:
            cpoly = robust_polyfit(Z, X, wt, deg, np.full(len(Z), W))
        edges = []
        for i in (0, 2):
            p = det.line_pts[i]
            edges.append(self._fit_line(p[:, 0], p[:, 1], cam, 1 if np.ptp(p[:, 0]) < 60 else 2)
                         if len(p) >= 3 else None)
        return self._describe(det.state, cam, cpoly, *edges)

    # ---------- sanity check ----------
    def sanity_check(self, det: Detection | None) -> Sanity:
        if det is None or det.state is None:
            return Sanity(None)
        sc = self.sc
        cam = self.camera_for(det)
        W = cam.lane_width
        lines = []
        for off, p in zip(OFFSETS, det.line_pts):
            if len(p) < sc.min_pts:
                continue
            X, Z = cam.to_ground(p[:, 1], p[:, 0])
            if np.ptp(Z) < 1e-6:
                continue
            lines.append((off, Z, np.polyfit(Z, X, 1)))   # straight segment per line
        worst = Sanity(True)
        tested = False
        for i in range(len(lines)):
            for j in range(i + 1, len(lines)):
                (oa, za, pa), (ob, zb, pb) = lines[i], lines[j]
                lo, hi = max(za.min(), zb.min()), min(za.max(), zb.max())
                if hi - lo < sc.min_overlap * W:
                    continue
                tested = True
                expect = abs(ob - oa) * W
                slope = 0.5 * (pa[0] + pb[0])
                cos = 1.0 / np.sqrt(1.0 + slope * slope)        # horizontal gap -> normal gap
                sep = np.abs(np.polyval(pb, [lo, hi]) - np.polyval(pa, [lo, hi])) * cos
                angle = abs(float(np.arctan(pa[0]) - np.arctan(pb[0])))
                change = abs(sep[1] - sep[0]) / expect
                err = abs(sep.mean() - expect) / expect
                worst = Sanity(True, max(worst.angle, angle), max(worst.width_change, change),
                               max(worst.width_err, err))
        if not tested:
            return Sanity(None)
        ok = (worst.angle <= sc.max_angle and worst.width_change <= sc.max_width_change
              and worst.width_err <= sc.max_width_err)
        return replace(worst, ok=bool(ok))
