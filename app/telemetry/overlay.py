"""Overlay drawing (stage 3a): yellow road-centre line + Wheel % / Speed % HUD.

Drawn on the frame at its own resolution; LaneState polynomials are in proc px
(DetectorConfig.proc_w x proc_h) and are scaled up here. Edge lines are drawn
thin and grey so the required yellow centre line stays the main mark.
"""
from __future__ import annotations

import cv2
import numpy as np

from app.vision.lane_state import LaneState

YELLOW = (0, 255, 255)   # BGR
GREY = (170, 170, 170)
WHITE = (255, 255, 255)
RED = (0, 0, 255)
TIER_NAMES = ("centre", "edges", "one row", "held")


def _poly_points(poly, y_top: float, y_bot: float, sx: float, sy: float, n: int = 24) -> np.ndarray:
    ys = np.linspace(y_top, y_bot, n)
    xs = np.polyval(poly, ys)
    return np.column_stack([xs * sx, ys * sy]).round().astype(np.int32)


def draw_overlay(frame: np.ndarray, state: LaneState | None, wheel: float, speed: float,
                 proc_size: tuple[int, int], y_top: float, ms: dict[str, float] | None = None,
                 copy: bool = True) -> np.ndarray:
    """`proc_size` = (w, h) of the space the polynomials are in; `y_top` = farthest row to draw (proc px)."""
    out = frame.copy() if copy else frame
    h, w = out.shape[:2]
    sx, sy = w / proc_size[0], h / proc_size[1]
    lw = max(2, round(4 * h / 720))

    if state is not None:
        for poly in (state.left_poly, state.right_poly):
            if poly is not None:
                cv2.polylines(out, [_poly_points(poly, y_top, proc_size[1] - 1, sx, sy)], False, GREY,
                              max(1, lw // 2), cv2.LINE_AA)
        colour = YELLOW if state.fallback_tier < 3 else RED
        cv2.polylines(out, [_poly_points(state.center_poly, y_top, proc_size[1] - 1, sx, sy)], False,
                      colour, lw, cv2.LINE_AA)

    # HUD: a dark box with wheel / speed, a wheel bar, and the status line
    scale = h / 720
    font, fs, th = cv2.FONT_HERSHEY_SIMPLEX, 0.9 * scale, max(1, round(2 * scale))
    pad = round(10 * scale)
    box_w, box_h = round(330 * scale), round(118 * scale)
    roi = out[pad:pad + box_h, pad:pad + box_w]
    roi[:] = (roi * 0.35).astype(out.dtype)
    x0, y = pad * 2, pad + round(32 * scale)
    cv2.putText(out, f"Wheel {wheel:5.1f}%", (x0, y), font, fs, WHITE, th, cv2.LINE_AA)
    cv2.putText(out, f"Speed {speed:5.1f}%", (x0, y + round(34 * scale)), font, fs, WHITE, th, cv2.LINE_AA)
    # wheel bar: centre tick = 50 (straight)
    bx0, bx1, by = x0, x0 + round(290 * scale), y + round(52 * scale)
    cv2.line(out, (bx0, by), (bx1, by), GREY, 1, cv2.LINE_AA)
    cv2.line(out, ((bx0 + bx1) // 2, by - 6), ((bx0 + bx1) // 2, by + 6), GREY, 1, cv2.LINE_AA)
    bx = round(bx0 + (bx1 - bx0) * np.clip(wheel, 0, 100) / 100)
    cv2.circle(out, (bx, by), max(3, round(6 * scale)), YELLOW, -1, cv2.LINE_AA)

    status = "no lane" if state is None else (
        f"conf {state.confidence:.2f}  {TIER_NAMES[state.fallback_tier]}")
    if ms:
        status += "  " + " ".join(f"{k} {v:.1f}" for k, v in ms.items()) + " ms"
    cv2.putText(out, status, (pad, h - pad), font, 0.6 * scale, WHITE, max(1, th - 1), cv2.LINE_AA)
    return out
