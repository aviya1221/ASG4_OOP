"""S14y3: synthetic pink corrugated-plastic board in the car camera (proc 640 x 360).

Built on app/tests/synthetic_road.paper_frame (same lane geometry as the S14y2 pink tests), then:
  colour   paper -> pink HSV (measured: H 176-1, S 79-85 cool / 110 warm, V ~0.97 x label white),
           floor -> grey tile (measured: H 16-20, S 61-79, V 0.71 / 0.82 x pink) with grout lines
  flutes   V ripple in GROUND coordinates (lane widths): pitch 0.08 lane widths (4 mm on a 5 cm lane),
           angle 0 = flutes along the heading (converge on the vanishing point like lane lines),
           90 = across; depth `amp` = trough V drop (photo top-down: < 0.01)
  glare    blend to white: a band across (rows) or a lamp streak along the view (columns)
  label    white rectangle 0.86 x 1.0 lane widths (4.3 x 5 cm) with a barcode (0.6 mm bars at 1.5 mm)
  edge     board ends (far edge across the view or side edge) on grey tile, a dark shadow line under it
  seam     a dark gap between two sheets (0.03 lane widths), across or along
Rendered at 3x and area-averaged (camera blur), + Gaussian noise 2.4 V (photo local std).
Ground coordinates: depth Z = f / w(y) lane widths with f = 278 px (hfov 98 deg over 640 px), lateral
X = (x - vp_x) / w(y), w(y) = k (y - vp_y): the detector's own lane-width model."""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import cv2
import numpy as np

from app.tests.synthetic_road import MARKER, PAPER, WOOD, paper_frame
from app.vision.lane_detector import DetectorConfig

BASE = replace(DetectorConfig.from_yaml(), polarity="dark_on_light")
F_PX = 320.0 / np.tan(np.radians(49.0))      # 278 px
SS = 3                                         # supersampling


def hsv2bgr(h, s, v):
    return tuple(int(x) for x in cv2.cvtColor(np.uint8([[[h % 180, s, v]]]), cv2.COLOR_HSV2BGR)[0, 0])


@dataclass
class Scene:
    pink: tuple = (176, 80, 235)          # H, S, V of the board
    floor: tuple = (20, 61, 167)          # grey tile (cool photo: V 0.71 x pink)
    ink: tuple | None = MARKER            # BGR of the line ink; None = blank board
    ink_w: float = 1.0                    # line width factor (paper_frame: 0.06 lane widths = 3 mm)
    shift: float = 0.3
    flute_amp: float = 0.0
    flute_deg: float = 0.0
    flute_pitch: float = 0.08
    flute_ridge: float = 0.0              # specular: thin bright ridge line, blend to white
    glare: tuple | None = None            # ("rows", z_centre, width_lw, g) or ("cols", x_centre, width_lw, g)
    label: tuple | None = None            # (X_left, Z_near, bars "along" / "across") lane widths
    edge: tuple | None = None             # ("far", Z) or ("side", X)
    seam: tuple | None = None             # ("across", Z) or ("along", X)
    noise: float = 2.4
    seed: int = 0
    tags: dict = field(default_factory=dict)


def _ground(H, W, c):
    y, x = np.mgrid[0:H, 0:W].astype(np.float64)
    y = (y + 0.5) / SS - 0.5
    x = (x + 0.5) / SS - 0.5
    d = np.maximum(y - c.vp_y, 1e-3)
    w = c.k_width * d
    return F_PX / w, (x - c.vp_x) / w, y > c.vp_y + 4


def render(sc: Scene, c: DetectorConfig = BASE) -> tuple[np.ndarray, callable]:
    W, H = c.proc_w, c.proc_h
    base, centre = paper_frame(c, centre_shift=sc.shift, margin=3.0)   # board fills the view unless edge
    board = np.all(base == PAPER, axis=2)
    lines = np.all(base == MARKER, axis=2)
    if sc.ink_w != 1.0 and sc.ink is not None:                         # redraw lines thinner / wider
        lines[:] = False
        for off in (-1.0, 0.0, 1.0):
            for yy in range(int(c.vp_y) + 4, H):
                if off == 0.0 and (yy // 24) % 2:
                    continue
                wy = c.k_width * (yy - c.vp_y)
                x = centre(yy) + off * wy
                half = max(0.5, 0.03 * wy * sc.ink_w)
                x0, x1 = int(round(x - half)), int(round(x + half))
                lines[yy, max(x0, 0):max(min(x1 + 1, W), 0)] = True
    # supersampled layers
    Z, X, valid = _ground(H * SS, W * SS, c)
    up = lambda m: cv2.resize(m.astype(np.uint8), (W * SS, H * SS), interpolation=cv2.INTER_NEAREST) > 0
    on_board = up(board | lines) & valid
    img = np.empty((H * SS, W * SS, 3), np.float64)
    img[:] = hsv2bgr(*sc.pink)
    # flutes (V ripple) and specular ridges
    t = np.radians(sc.flute_deg)
    u = (X * np.cos(t) + Z * np.sin(t)) / sc.flute_pitch
    if sc.flute_amp:
        img *= (1.0 - sc.flute_amp * (0.5 + 0.5 * np.cos(2 * np.pi * u)))[..., None]
    if sc.flute_ridge:
        ridge = np.clip(1.0 - np.abs((u % 1.0) - 0.5) / 0.08, 0, 1) * sc.flute_ridge
        img = img * (1 - ridge[..., None]) + 255.0 * ridge[..., None]
    if sc.glare:
        kind, pos, wid, g = sc.glare
        q = (Z if kind == "rows" else X) - pos
        gm = g * np.exp(-0.5 * (q / wid) ** 2)
        img = img * (1 - gm[..., None]) + 255.0 * gm[..., None]
    # lines (on top of the board texture)
    if sc.ink is not None:
        img[up(lines) & valid] = sc.ink
    # label + barcode
    if sc.label:
        x0, z0, bars = sc.label
        lab = (X >= x0) & (X <= x0 + 0.86) & (Z >= z0) & (Z <= z0 + 1.0)
        img[lab] = hsv2bgr(15, 20, 248)
        bx, bz = (X - x0 - 0.12), (Z - z0 - 0.1)
        inner = (bx >= 0) & (bx <= 0.6) & (bz >= 0) & (bz <= 0.8)
        # bars "along" the heading (the board's long side when driving along it, as in the photo) = thin
        # lines of constant X, so the stripes alternate across X; "across" = lines of constant Z
        coord = bx if bars == "along" else bz
        rng = np.random.default_rng(7)
        widths = rng.choice([0.012, 0.012, 0.024, 0.036], 40)
        edges = np.cumsum(np.ravel(np.column_stack([widths, rng.choice([0.012, 0.024], 40)])))
        k = np.searchsorted(edges, coord)
        img[inner & (k % 2 == 0) & (coord <= edges[-1])] = (30, 30, 30)
    # board edge -> floor with grout + shadow line
    floor_m = ~on_board
    if sc.edge:
        kind, pos = sc.edge
        off = (Z > pos) if kind == "far" else (X > pos if pos > 0 else X < pos)
        floor_m |= off & valid
        q = (Z - pos) if kind == "far" else (np.abs(X) - abs(pos))
        shadow = valid & (q > 0) & (q < 0.06)
        floor_m &= ~shadow
        img[shadow] = hsv2bgr(sc.floor[0], sc.floor[1], int(sc.floor[2] * 0.55))
    if floor_m.any():
        fl = np.full_like(img, hsv2bgr(*sc.floor))
        grout = (np.abs(((X * 0.05 + 0.13) / 0.6) % 1.0 - 0.5) > 0.497) | (np.abs(((Z * 0.05 + 0.31) / 0.6) % 1.0 - 0.5) > 0.497)
        fl[grout] *= 0.86
        img[floor_m] = fl[floor_m]
    if sc.seam:
        kind, pos = sc.seam
        q = (Z if kind == "across" else X) - pos
        img[valid & (np.abs(q) < 0.015) & ~floor_m] = hsv2bgr(sc.pink[0], sc.pink[1], int(sc.pink[2] * 0.45))
    img[~valid] = hsv2bgr(*sc.floor)                    # above the horizon: room / wall
    out = cv2.resize(np.clip(img, 0, 255).astype(np.float32), (W, H), interpolation=cv2.INTER_AREA)
    if sc.noise:
        out += np.random.default_rng(sc.seed).normal(0, sc.noise, out.shape)
    return np.clip(out, 0, 255).astype(np.uint8), centre


def plain(sc: Scene) -> Scene:
    """The start-up view: same board colour, light and flutes, no label / edge / glare / seam."""
    return replace(sc, glare=None, label=None, edge=None, seam=None)
