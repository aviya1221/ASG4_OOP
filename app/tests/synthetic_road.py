"""Draw simple synthetic road frames for detector and filter unit tests."""
from __future__ import annotations

import cv2
import numpy as np

from app.vision.lane_detector import DetectorConfig

ASPHALT = (70, 50, 40)      # BGR, inside the real.yaml asphalt HSV range
OFFROAD = (120, 180, 200)   # beige
WHITE = (240, 240, 240)


def road_frame(cfg: DetectorConfig, centre_shift: float = 0.0, slope: float = 0.0,
               lines: tuple[bool, bool, bool] = (True, True, True), size: tuple[int, int] | None = None,
               dash_period: int = 24) -> tuple[np.ndarray, callable]:
    """Straight road through the vanishing point. `centre_shift` moves the road centre at the
    near row by that many lane widths (+ = right). Returns the frame and true centre x(y)."""
    W, H = cfg.proc_w, cfg.proc_h
    vx, vy, k = cfg.vp_x, cfg.vp_y, cfg.k_width
    s = slope + centre_shift * k            # centre: x = vx + s * (y - vy)

    def centre(y):
        return vx + s * (np.asarray(y, float) - vy)

    img = np.full((H, W, 3), OFFROAD, np.uint8)
    top = int(vy) + 4
    ys = np.arange(top, H)
    w = k * (ys - vy)
    left, right = centre(ys) - w, centre(ys) + w
    poly = np.concatenate([np.column_stack([left, ys]), np.column_stack([right, ys])[::-1]])
    cv2.fillPoly(img, [poly.astype(np.int32)], ASPHALT)
    for on, off in zip(lines, (-1.0, 0.0, 1.0)):
        if not on:
            continue
        for y, wy in zip(ys, w):
            if off == 0.0 and (y // dash_period) % 2:
                continue
            x = centre(y) + off * wy
            half = max(1.0, 0.03 * wy)
            cv2.line(img, (int(round(x - half)), int(y)), (int(round(x + half)), int(y)), WHITE, 1)
    if size is not None:
        img = cv2.resize(img, size, interpolation=cv2.INTER_LINEAR)
    return img, centre


PAPER = (235, 238, 240)     # BGR, white paper mat (S9c)
MARKER = (25, 25, 25)       # black marker line
WOOD = (60, 95, 140)        # brown wood floor around the mat


def paper_frame(cfg: DetectorConfig, centre_shift: float = 0.0, k_scale: float = 1.0,
                lines: tuple[bool, bool, bool] = (True, True, True), margin: float = 0.4,
                dash_period: int = 24) -> tuple[np.ndarray, callable]:
    """Hand-drawn race mat (S9c): white paper on a wood floor, black lines, a white margin of
    `margin` lane widths outside each edge line. `k_scale` scales the lane width against
    cfg.k_width (a different camera height). Returns the frame and true centre x(y)."""
    W, H = cfg.proc_w, cfg.proc_h
    vx, vy, k = cfg.vp_x, cfg.vp_y, cfg.k_width * k_scale
    s = centre_shift * k

    def centre(y):
        return vx + s * (np.asarray(y, float) - vy)

    img = np.full((H, W, 3), WOOD, np.uint8)
    top = int(vy) + 4
    ys = np.arange(top, H)
    w = k * (ys - vy)
    m = (1.0 + margin) * w
    poly = np.concatenate([np.column_stack([centre(ys) - m, ys]), np.column_stack([centre(ys) + m, ys])[::-1]])
    cv2.fillPoly(img, [poly.astype(np.int32)], PAPER)
    for on, off in zip(lines, (-1.0, 0.0, 1.0)):
        if not on:
            continue
        for y, wy in zip(ys, w):
            if off == 0.0 and (y // dash_period) % 2:
                continue
            x = centre(y) + off * wy
            half = max(1.0, 0.03 * wy)
            cv2.line(img, (int(round(x - half)), int(y)), (int(round(x + half)), int(y)), MARKER, 1)
    return img, centre
