"""Board check (S15d): a few seconds standing on the start line -> paper colour / ink colour / contrast + a profile.

Read-out only: the user confirms the recommended profile in the page (decided 2026-12-09: automatic
recommendation + manual confirmation, never a silent switch). Pixels: the detector's scan region
(rows `scan_top`..`scan_bottom` of the proc frame), every 2nd pixel, every frame given.

- paper = pixels at or above the region's V median (the bright half); its colour is the median S and the
  circular mean hue. Named **pink** when S >= `pink_s` (30) and the hue is in the detector's pink gate (H >= 150
  or <= 12, as `line_hue_paper_h`; S 20-29 there = white + a "faint pink cast" warning: the white home board
  under the warm room lamp reads H 137-174 S 21-22, 093559), **warm** when H 13-40 with S >= `warm_s` (floor, or warm-lit paper),
  else **white** (this camera reads white paper S 20-86 with a bluish H ~100-120 cast, S14y2).
- ink = dark (V <= `line_v_rel` x paper V) or saturated (S >= paper S + `ink_s_delta`, hue outside the
  warm skip 8-55); named by the coloured (not dark) ink's mean hue (blue 90-135, green 36-89, purple 136-159,
  red otherwise) when it covers >= `min_coloured` (1.5 %) of the region, else **black**. Not "more coloured
  than dark": floor / carpet in view counts as dark (friend's board f0: 6-7 % dark, 4-5 % blue; the home
  boards' coloured share is <= 0.6 %).
- contrast = paper V / ink V (medians); ink share = ink pixels / region pixels.

S14y5, saturated pink-family boards only (paper S >= `TINT_S` 60 and H 140..16); anything below is read exactly as
above (the white home board under the warm lamp reads "pink" up to S 56, and its bluish shadows S ~67 would
pass the hue rule as blue ink):

- glare: when a washed-out band pulls the bright half's S down, paper S / H come from the board's most common
  strong colour instead (`_under_glare`: pink-hued S >= 45 pixels cover >= 20 % of the region and >= 80 % of the
  non-dark pixels are pink-hued or neutral; taken only if that colour's S >= `TINT_S`).
- coloured ink also by the detector's hue rule: hue >= 30 from the paper's and S >= paper S + 30. If that finds
  nothing, another hue with S >= 60 still names the ink, with a "detector may not see it" warning.
- nothing found at all: V <= 0.65 x paper V reads as faint black ink, with a warning.
- a warning when the board hue is at the edge of the detector's pink gate (H 10-16 / 150-155, paper S >= 75:
  the white board with the floor in view reads H 12 S 66, 095802).

Recommendation: the first profile (default first) whose `match:` in profiles.yaml lists this paper and ink
(a profile without `match:` matches nothing; `[any]` matches everything). Warnings when the view is
doubtful (warm paper, little ink, low contrast of black ink, frames that change = the car moved: mean |dV|
standing 0.2-0.9 on the set recordings, rolling / driving 1.2-21; limit 2).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import cv2
import numpy as np

from app.vision.lane_detector import DetectorConfig


@dataclass
class BoardReading:
    frames: int
    paper: str
    paper_hsv: tuple[int, int, int]
    ink: str
    ink_hsv: tuple[int, int, int]
    ink_share: float
    contrast: float
    motion: float                      # median over frame pairs of the mean |V - next V| in the region
    warnings: list[str] = field(default_factory=list)
    profile: str | None = None
    reason: str = ""

    def as_dict(self) -> dict:
        return asdict(self)

    def line(self) -> str:
        return (f"paper {self.paper} HSV{self.paper_hsv} | ink {self.ink} HSV{self.ink_hsv} share "
                f"{100 * self.ink_share:.1f} % | contrast {self.contrast:.2f} | -> {self.profile or '-'}"
                + (f" | check: {'; '.join(self.warnings)}" if self.warnings else ""))


def _circ_mean_h(h: np.ndarray) -> int:
    a = h.astype(np.float64) * (np.pi / 90.0)
    m = np.arctan2(np.sin(a).mean(), np.cos(a).mean()) * 90.0 / np.pi
    return int(round(m)) % 180


def pink_hue(h: int) -> bool:
    return h >= 150 or h <= 12


def paper_name(h: int, s: int, pink_s: int = 30, warm_s: int = 40) -> str:
    if s >= pink_s and pink_hue(h):
        return "pink"
    if s >= warm_s and 13 <= h <= 40:
        return "warm"
    return "white"


TINT_S = 60


def tinted_board(h: int, s: int) -> bool:
    """S14y5: a saturated pink-family board, salmon up to H 16 (reads "warm") and magenta from H 140 included."""
    return s >= TINT_S and (h >= 140 or h <= 16)


def _under_glare(h: np.ndarray, s: np.ndarray, v: np.ndarray, pv: int, line_v_rel: float) -> tuple[int, int] | None:
    """(hue, S) of a pink board whose bright half is washed out by glare, else None. Needs strong pink on
    >= 20 % of the region, and >= 80 % of the non-dark pixels pink-hued or neutral (S < 12): a bluish-cast
    white board with a red object in view is not taken."""
    lit = v > line_v_rel * pv
    pink = (h >= 150) | (h <= 12)
    strong = lit & pink & (s >= 45)
    if strong.mean() < 0.2 or (lit & (pink | (s < 12))).sum() < 0.8 * lit.sum():
        return None
    hist = np.convolve(np.bincount(s[strong], minlength=256), np.ones(9), mode="same")
    return _circ_mean_h(h[strong]), int(hist.argmax())                  # the most common S, not the median


def ink_name(h: int) -> str:
    if 90 <= h <= 135:
        return "blue"
    if 36 <= h <= 89:
        return "green"
    if 136 <= h <= 159:
        return "purple"
    return "red"


def read_board(frames: list[np.ndarray], det_cfg: DetectorConfig | None = None, *, ink_s_delta: int = 60,
               min_ink: float = 0.005, min_coloured: float = 0.015, min_contrast: float = 1.4,
               max_motion: float = 2.0) -> BoardReading:
    """Paper / ink read-out over `frames` (BGR, any size; resized to the detector's proc size)."""
    c = det_cfg or DetectorConfig.from_yaml()
    if not frames:
        raise ValueError("no frames")
    y0, y1 = int(c.scan_top * c.proc_h), int(c.scan_bottom * c.proc_h) + 1
    hsv = []
    for f in frames:
        if f.shape[1] != c.proc_w or f.shape[0] != c.proc_h:
            f = cv2.resize(f, (c.proc_w, c.proc_h), interpolation=cv2.INTER_AREA)
        hsv.append(cv2.cvtColor(f[y0:y1:2, ::2], cv2.COLOR_BGR2HSV))
    stack = np.stack(hsv)                               # (n, rows, cols, 3)
    motion = (float(np.median([np.mean(cv2.absdiff(a[..., 2], b[..., 2])) for a, b in zip(stack, stack[1:])]))
              if len(stack) > 1 else 0.0)
    px = stack.reshape(-1, 3)
    h, s, v = px[:, 0], px[:, 1].astype(np.int32), px[:, 2].astype(np.int32)
    bright = v >= np.median(v)
    ph, ps, pv = _circ_mean_h(h[bright]), int(np.median(s[bright])), int(np.median(v[bright]))
    if pink_hue(ph):
        board = _under_glare(h, s, v, pv, c.line_v_rel)
        if board is not None and board[1] >= max(TINT_S, ps + 10):      # glare pulled the median down
            ph, ps = board
    dark = v <= c.line_v_rel * pv
    lo, hi = c.line_sat_skip_h
    warm = (h >= lo) & (h <= hi)
    coloured = (s >= ps + ink_s_delta) & ~warm & ~dark
    tinted = tinted_board(ph, ps)
    faint_colour = faint_dark = False
    if tinted:
        d = np.abs(h.astype(np.int32) - ph)
        other = (np.minimum(d, 180 - d) >= 30) & ~warm & ~dark
        coloured |= other & (s >= ps + 30)                              # the detector's hue rule
        if coloured.mean() < min_coloured:
            weak = other & (s >= 60)
            if weak.mean() >= min_coloured:
                coloured |= weak
                faint_colour = True
        if (dark | coloured).mean() < min_ink:
            weak = v <= 0.65 * pv
            if weak.mean() >= min_ink:
                dark, faint_dark = weak, True
    ink = dark | coloured
    share = float(ink.mean())
    if ink.any():
        iv = int(np.median(v[ink]))
        if coloured.mean() >= min_coloured:
            ih, is_ = _circ_mean_h(h[coloured]), int(np.median(s[coloured]))
            iname = ink_name(ih)
        else:
            ih, is_ = _circ_mean_h(h[dark]), int(np.median(s[dark]))
            iname = "black"
    else:
        ih = is_ = iv = 0
        iname = "none"
    contrast = pv / max(iv, 1) if ink.any() else 0.0
    pname = paper_name(ph, ps)
    warn = []
    if pname == "white" and 20 <= ps < 30 and pink_hue(ph):
        warn.append(f"faint pink cast (S {ps}): a very light pink board or a tinted lamp")
    if pname == "warm":
        warn.append("warm paper: floor in view or a warm lamp; point the car at the board")
    if tinted and ps >= 75 and (10 <= ph <= 16 or 150 <= ph <= 155):
        warn.append(f"board hue H {ph} is at the edge of the pink range: the detector may lose coloured ink")
    if faint_colour and iname not in ("black", "none"):
        warn.append(f"faint {iname} ink (S {is_} on paper S {ps}): the detector may not see it")
    if faint_dark and iname == "black":
        warn.append(f"faint dark ink (V {iv} on paper V {pv}): the detector may not see it")
    if share < min_ink:
        warn.append(f"little ink ({100 * share:.1f} %): lines not in view?")
    if iname == "black" and contrast < min_contrast:      # coloured ink can be as bright as the paper
        warn.append(f"low contrast {contrast:.2f}")
    if motion > max_motion:
        warn.append(f"the view changed (motion {motion:.1f}): stand still")
    return BoardReading(len(frames), pname, (ph, ps, pv), iname, (ih, is_, iv), round(share, 4),
                        round(contrast, 2), round(motion, 2), warn)


def recommend(reading: BoardReading, profiles: dict, default: str | None = None) -> BoardReading:
    """Fill `profile` / `reason`: the first profile (the default one first) whose `match` lists the paper
    and the ink (`any` = every value). `profiles`: {name: Profile} with `extra["match"]`."""
    order = ([default] if default in profiles else []) + [n for n in profiles if n != default]
    for name in order:
        m = profiles[name].extra.get("match") or {}
        papers, inks = m.get("paper") or [], m.get("ink") or []
        ok_p = "any" in papers or reading.paper in papers
        ok_i = "any" in inks or reading.ink in inks
        if ok_p and ok_i:
            reading.profile = name
            reading.reason = f"{name} lists paper {reading.paper} + ink {reading.ink}"
            return reading
    reading.profile = default
    reading.reason = f"no profile lists paper {reading.paper} + ink {reading.ink}: default {default}"
    reading.warnings.append(reading.reason)
    return reading
