"""FPV renderer for the full-render sim mode (S8): top-down texture -> camera image.

The camera is the same flat-ground pinhole `CameraModel` the BEV path inverts
(app/vision/camera_model.py), built in METRES for the run's car: pitch from the
detector's vanishing row, focal length from the car's (randomised) hfov, and the
height that makes one lane `lane_w_m` wide match the detector's width slope k.
So a straight lane renders exactly where the detector's width model expects it,
and the bypass (which uses the same geometry analytically) and the full render
see the same road.

One frame = one homography: texture px -> world (m) -> camera ground (X right,
Z forward) -> image px, applied with `cv2.warpPerspective` to the rows below the
horizon only. Rows above it get a static room backdrop.

Image effects, per run (`RenderEffects`): blur sigma, gamma, a slowly drifting
exposure gain, sensor noise from a pre-drawn bank, pitch jitter (bumps move the
horizon row; the real videos show up to 60 px, `pitch_jitter_px` is the s.d. of an
AR(1) process) and motion blur (the mean of `blur_poses` renders spread over the
shutter time along the car's motion: near rows smear by many px, far rows barely). Lens distortion and camera yaw are not modelled (S13 measures them).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import cv2
import numpy as np

from app.sim.track_gen import Track, render_topdown
from app.sim.vehicle import CarParams
from app.vision.camera_model import CameraModel
from app.vision.lane_detector import DetectorConfig


@dataclass(frozen=True)
class RenderEffects:
    blur_sigma: tuple = (0.6, 1.3)       # px, uniform per run
    gamma: tuple = (0.8, 1.25)           # per run
    gain_sd: float = 0.10                # exposure gain s.d. (AR(1), tau 1 s)
    noise_sd: tuple = (2.0, 7.0)         # sensor noise, grey levels, per run
    pitch_jitter_px: float = 6.0         # horizon row s.d. (AR(1), tau 0.25 s)
    exposure_s: tuple = (0.0, 0.0)       # motion blur: shutter time, uniform per run (0 = none)
    blur_poses: int = 3                  # renders averaged over the shutter time
    texture_px_per_m: float = 200.0

    @classmethod
    def none(cls) -> "RenderEffects":
        return cls(blur_sigma=(0.0, 0.0), gamma=(1.0, 1.0), gain_sd=0.0, noise_sd=(0.0, 0.0),
                   pitch_jitter_px=0.0, exposure_s=(0.0, 0.0))


class FpvRenderer:
    def __init__(self, track: Track, car: CarParams, det_cfg: DetectorConfig | None = None,
                 effects: RenderEffects | None = None, rng: np.random.Generator | None = None,
                 texture_seed: int | None = 0):
        self.c = det_cfg or DetectorConfig.from_yaml()
        self.fx = effects if effects is not None else RenderEffects()
        self.rng = rng if rng is not None else np.random.default_rng(0)
        self.cam0 = CameraModel.from_detector(self.c, hfov_deg=car.hfov_deg, lane_width=track.lane_w)
        self.cam = self.cam0
        self.cam_forward = car.cam_forward_m
        self.size = (self.c.proc_w, self.c.proc_h)
        tex, (lo, ppm) = render_topdown(track, self.fx.texture_px_per_m, seed=texture_seed)
        self.tex = tex
        h = tex.shape[0]
        # texture px (u, v) -> world (x, y): x = lo_x + u/ppm, y = lo_y + (h - v)/ppm
        self.T_t2w = np.array([[1 / ppm, 0, lo[0]], [0, -1 / ppm, lo[1] + h / ppm], [0, 0, 1]])
        self.floor = tuple(int(v) for v in np.median(tex[:4, :4].reshape(-1, 3), axis=0))
        self.backdrop = self._backdrop()
        r = self.rng
        self.blur = float(r.uniform(*self.fx.blur_sigma))
        self.exposure = float(r.uniform(*self.fx.exposure_s))
        self.gamma = float(r.uniform(*self.fx.gamma))
        self._ramp = np.arange(256) / 255.0
        nsd = float(r.uniform(*self.fx.noise_sd))
        W, H = self.size
        # grey noise (same on all channels), int16 so cv2.add saturates instead of wrapping
        self.noise_bank = ([np.repeat(r.normal(0, nsd, (H, W, 1)), 3, axis=2).astype(np.int16)
                            for _ in range(6)] if nsd > 0.5 else [])
        self.reset()

    def reset(self) -> None:
        self._gain = 0.0
        self._pitch_px = 0.0
        self._t: float | None = None
        self._k = 0

    def _backdrop(self) -> np.ndarray:
        """Room above the mat: light walls fading to a darker band at the floor line, plus a
        few dark vertical blocks (furniture, legs) so the top half is not empty."""
        W, H = self.size
        y = np.linspace(0, 1, H)[:, None, None]
        wall = np.array([205, 210, 215], np.float32) * (1 - 0.35 * y)
        img = np.broadcast_to(wall, (H, W, 3)).copy()
        rng = np.random.default_rng(1)
        for _ in range(6):
            x0 = int(rng.uniform(0, W - 40))
            w = int(rng.uniform(15, 80))
            y0 = int(rng.uniform(0.1, 0.4) * H)
            img[y0:, x0:x0 + w] = rng.uniform(40, 140, 3)
        return img.astype(np.uint8)

    def homography(self, cam: CameraModel, x: float, y: float, psi: float) -> np.ndarray:
        """Texture px -> image px for a camera at world (x, y) heading psi."""
        rx, ry = math.sin(psi), -math.cos(psi)       # right
        fx, fy = math.cos(psi), math.sin(psi)        # forward
        T_w2g = np.array([[rx, ry, -(rx * x + ry * y)], [fx, fy, -(fx * x + fy * y)], [0, 0, 1]])
        return cam.H_g2i @ T_w2g @ self.T_t2w

    def _jitter(self, t: float) -> None:
        dt = 0.0 if self._t is None else max(t - self._t, 0.0)
        self._t = t
        r, fx = self.rng, self.fx
        if fx.pitch_jitter_px > 0:
            a = math.exp(-dt / 0.25)
            self._pitch_px = a * self._pitch_px + math.sqrt(1 - a * a) * fx.pitch_jitter_px * r.normal()
            y0 = self.c.vp_y + self._pitch_px
            self.cam = replace(self.cam0, pitch=math.atan2(self.cam0.cy - y0, self.cam0.f))
        if fx.gain_sd > 0:
            a = math.exp(-dt / 1.0)
            self._gain = a * self._gain + math.sqrt(1 - a * a) * fx.gain_sd * r.normal()

    def render(self, x: float, y: float, psi: float, t: float = 0.0, v: float = 0.0,
               yaw_rate: float = 0.0) -> np.ndarray:
        """BGR proc-size frame from the camera pose (world metres, heading psi). With an
        exposure time, `v` (m/s) and `yaw_rate` (rad/s, CCW) smear it over the shutter."""
        self._jitter(t)
        W, H = self.size
        cam = self.cam
        # first row safely below the horizon (Z there is far beyond the texture: floor colour)
        y_top = int(min(max(math.ceil(cam.horizon_y + 2), 0), H - 1))
        shift = np.array([[1, 0, 0], [0, 1, -y_top], [0, 0, 1]])

        def warp(px, py, ppsi):
            return cv2.warpPerspective(self.tex, shift @ self.homography(cam, px, py, ppsi), (W, H - y_top),
                                       flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                       borderValue=self.floor)

        out = self.backdrop.copy()
        n = self.fx.blur_poses
        if self.exposure > 0 and abs(v) > 0.05 and n > 1:
            acc = np.zeros((H - y_top, W, 3), np.float32)
            for k in range(n):           # poses back along the motion, shutter closes at t
                dt = self.exposure * k / (n - 1)
                pk = psi - yaw_rate * dt
                acc += warp(x - v * dt * math.cos(psi - yaw_rate * dt / 2),
                            y - v * dt * math.sin(psi - yaw_rate * dt / 2), pk)
            out[y_top:] = (acc * (1.0 / n)).astype(np.uint8)
        else:
            out[y_top:] = warp(x, y, psi)
        if self.blur > 0.3:
            out = cv2.GaussianBlur(out, (0, 0), self.blur)
        if self._gain != 0.0 or self.gamma != 1.0:      # exposure gain, then gamma, as one LUT
            lut = np.clip((np.clip(self._ramp * (1.0 + self._gain), 0, 1) ** self.gamma) * 255.0, 0, 255)
            out = cv2.LUT(out, lut.astype(np.uint8))
        if self.noise_bank:
            n = self.noise_bank[self._k % len(self.noise_bank)]
            self._k += 1
            out = cv2.add(out, n, dtype=cv2.CV_8U)
        return out

    def render_pose(self, veh, t: float = 0.0) -> np.ndarray:
        """Frame seen by a `Vehicle` (camera `cam_forward_m` ahead of the rear axle)."""
        p = veh.point(self.cam_forward)
        yaw_rate = -veh.v * math.tan(veh.delta) / veh.p.wheelbase_m    # + delta = right = clockwise
        return self.render(float(p[0]), float(p[1]), float(veh.psi), t, veh.v, yaw_rate)
