"""S14y: perception under other lighting. (1) auto polarity voted with absolute median V, so a
paper board with beige floor in view at start-up (095802) became the dark mat; `auto_rule:
contrast` votes with the per-band median / p98 V instead. (2) paper_guard's warm test dropped
warm-lit paper (093559); `guard_warm_dark` drops a warm-only failure only when brightness fails
on a judged row too. Both off by default (the old behaviour bit for bit)."""
from dataclasses import replace

import numpy as np

from app.tests.synthetic_road import PAPER, WOOD, paper_frame, road_frame
from app.tests.test_clutter_guard import WOOD_FLOOR, _off_board
from app.vision.lane_detector import DetectorConfig, LaneDetector

BASE = replace(DetectorConfig.from_yaml(), polarity="dark_on_light")
AUTO = replace(DetectorConfig.from_yaml(), polarity="auto", auto_rule="contrast")
CAND = replace(BASE, paper_guard=True, guard_warm_dark=True)
BEIGE_DIM = (80, 100, 115)      # BGR: beige tiled floor in a dim room (median band V ~100 with it in view)


def _vote(cfg, img) -> str:
    det = LaneDetector(cfg)
    for _ in range(cfg.auto_frames):
        det.detect(img)
    return det.polarity


def _floor_view(img: np.ndarray) -> np.ndarray:
    """Car at the board's right edge, start-up: the right part of the view is dim beige floor."""
    out = img.copy()
    out[:, int(0.62 * out.shape[1]):] = BEIGE_DIM
    out[np.all(out == WOOD, axis=2)] = BEIGE_DIM
    return out


def _gain(img: np.ndarray, g: float) -> np.ndarray:
    return np.clip(img.astype(float) * g, 0, 255).astype(np.uint8)


def _tint(img: np.ndarray, bgr_mul) -> np.ndarray:
    return np.clip(img.astype(float) * np.array(bgr_mul), 0, 255).astype(np.uint8)


def test_defaults_unchanged():
    c = DetectorConfig()
    assert c.auto_rule == "median_v" and c.guard_warm_dark is False and c.guard_rows == 1.0


def test_contrast_votes_paper_with_dim_floor_in_view():
    img = _floor_view(paper_frame(BASE)[0])
    assert _vote(replace(AUTO, auto_rule="median_v"), _gain(img, 0.62)) == "light_on_dark"   # the 09:58 bug
    assert _vote(AUTO, _gain(img, 0.62)) == "dark_on_light"


def test_contrast_votes_paper_under_any_light_and_dark_mat_stays_dark():
    img = paper_frame(BASE)[0]
    for v in (img, _gain(img, 0.45), _tint(img, (0.7, 0.9, 1.0)), _tint(img, (1.0, 0.95, 0.75))):
        assert _vote(AUTO, v) == "dark_on_light"
    dark = road_frame(AUTO)[0]
    for v in (dark, _gain(dark, 0.6)):
        assert _vote(AUTO, v) == "light_on_dark"


def _learnt(cfg) -> LaneDetector:
    """Neutral paper at start-up (warm test on), as in the warm room before heading to the lamp."""
    det = LaneDetector(cfg)
    img = paper_frame(BASE)[0]
    for _ in range(cfg.guard_ref_frames):
        det.detect(img)
    assert not cfg.paper_guard or det._paper_ref < cfg.guard_warm_paper
    return det


def _warm_far(img: np.ndarray) -> np.ndarray:
    """Lamp ahead: the paper reads warm (cream, hue ~20, same brightness) on all but the nearest rows."""
    out = img.copy()
    y0 = int(BASE.vp_y) + 4
    y1 = int(BASE.scan_top * BASE.proc_h + 0.8 * (BASE.scan_bottom - BASE.scan_top) * BASE.proc_h)
    reg = out[y0:y1]
    reg[np.all(reg == PAPER, axis=2)] = (175, 215, 240)
    return out


def test_warm_lit_paper_kept_with_guard_warm_dark():
    img = _warm_far(paper_frame(BASE)[0])
    assert _learnt(replace(CAND, guard_warm_dark=False)).detect(img).state is None     # the 09:36 drop
    s = _learnt(CAND).detect(img).state
    assert s is not None and s.fallback_tier == 0


def test_cold_dim_and_shadowed_paper_kept():
    img = paper_frame(BASE)[0]
    shadow = img.copy()
    y = int(BASE.scan_bottom * BASE.proc_h) - 40
    shadow[y - 25:y + 25] = _gain(shadow[y - 25:y + 25], 0.6)          # a shadow band across the board
    for v in (_tint(img, (1.0, 0.92, 0.8)), _gain(img, 0.5), shadow):
        s = _learnt(CAND).detect(v).state
        assert s is not None and s.fallback_tier == 0


def test_warm_floor_still_dropped():
    """Board edge in view, floor beyond it: wood (warm and darker) is still rejected."""
    img = _off_board(WOOD_FLOOR, shift=0.5, edge=0.3)
    assert _learnt(replace(CAND, paper_guard=False)).detect(img).state is not None
    assert _learnt(CAND).detect(img).state is None


def test_guard_rows_ignores_far_rows():
    """guard_rows < 1: floor beyond the board's far edge (far rows only) no longer drops it."""
    img = paper_frame(BASE)[0]
    y_far = int(BASE.scan_top * BASE.proc_h + 0.3 * (BASE.scan_bottom - BASE.scan_top) * BASE.proc_h)
    img[:y_far] = WOOD_FLOOR
    near = _learnt(replace(CAND, guard_warm_dark=False, guard_rows=0.6)).detect(img)
    assert near.state is not None


# ---------- S14y2: race-day board may be light pink (lecturer, 2026-12-09) ----------
# Race configs: real.yaml (auto polarity, paper_guard on) + the candidate's detector section.
import cv2                                                              # noqa: E402
import pytest                                                           # noqa: E402

from app.tests.synthetic_road import MARKER                             # noqa: E402

_CFG = "app/control/config/tuned_real_comp_crawl_{}.yaml"
RACE_O2 = replace(DetectorConfig.from_yaml(), **DetectorConfig.overrides(_CFG.format("s14o2")))
RACE_Y2 = replace(DetectorConfig.from_yaml(), **DetectorConfig.overrides(_CFG.format("s14y2")))


def _hsv(h, s, v):
    return tuple(int(x) for x in cv2.cvtColor(np.uint8([[[h, s, v]]]), cv2.COLOR_HSV2BGR)[0, 0])


PINKS = {"pink36": _hsv(171, 36, 250), "pink56": _hsv(172, 56, 250), "pink77": _hsv(172, 77, 250),
         "salmon": _hsv(5, 61, 250)}
BLUES = {"blueS150": _hsv(110, 150, 200), "blueS122": _hsv(110, 122, 210)}


def _side(img):
    """Window light from one side: the left of the view at 0.55 x the right."""
    return np.clip(img.astype(float) * np.linspace(0.55, 1.0, img.shape[1])[None, :, None], 0, 255).astype(np.uint8)


LIGHTS = {"plain": lambda i: i, "gain": lambda i: _gain(i, 0.5), "cold": lambda i: _tint(i, (1.0, 0.95, 0.82)),
          "side": _side}


def _board(paper, ink, shift=0.3):
    img, centre = paper_frame(BASE, centre_shift=shift)
    p, m = np.all(img == PAPER, axis=2), np.all(img == MARKER, axis=2)
    img[p], img[m] = paper, ink
    return img, centre


def _race_err(cfg, img, centre, start):
    """Start-up on the plain board (polarity vote + paper_guard reference), then the lit frame:
    (tier, max centre error in lane widths) or None."""
    det = LaneDetector(cfg)
    for _ in range(cfg.auto_frames):
        det.detect(start)
    d = det.detect(img)
    if det.polarity != "dark_on_light" or d.state is None:
        return None
    ys = d.rows.astype(float)
    return d.state.fallback_tier, float(np.abs(np.polyval(d.state.center_poly, ys) - centre(ys)).max()
                                        / cfg.width_at(ys).min())


def test_hue_rule_default_off():
    c = DetectorConfig()
    assert c.line_hue_delta == 0.0 and RACE_O2.line_hue_delta == 0.0 and RACE_Y2.line_hue_delta > 0


@pytest.mark.parametrize("paper", list(PINKS))
@pytest.mark.parametrize("cfg", [RACE_O2, RACE_Y2], ids=["s14o2", "s14y2"])
def test_black_lines_on_pink_like_white(paper, cfg):
    """Black marker on light pink / salmon: the line test is V relative to the paper level, so pink
    changes nothing (gain, cold tint, side gradient too); tier 0, centre error as on white."""
    ref = _race_err(cfg, *_board(PAPER, MARKER), start=_board(PAPER, MARKER)[0])
    img, centre = _board(PINKS[paper], MARKER)
    for name, light in LIGHTS.items():
        r = _race_err(cfg, light(img), centre, start=img)
        assert r is not None and r[0] == 0 and r[1] <= ref[1] + 0.02, (paper, name, r)


@pytest.mark.parametrize("paper", list(PINKS))
def test_blue_lines_on_pink_need_the_hue_rule(paper):
    """Blue marker of moderate saturation: the +90 S step above pink paper (S 36-77) misses it in
    _s14o2 (plain light), the hue rule finds it like black under every light here."""
    for blue, ink in BLUES.items():
        img, centre = _board(PINKS[paper], ink)
        if blue == "blueS122":
            assert _race_err(RACE_O2, img, centre, start=img) is None, (paper, blue)
        for name, light in LIGHTS.items():
            r = _race_err(RACE_Y2, light(img), centre, start=img)
            assert r is not None and r[0] == 0 and r[1] < 0.15, (paper, blue, name, r)


def test_white_board_unchanged_by_the_hue_rule():
    """White (or bluish-lit / warm-lit white) paper: the rule stays off, same centre as _s14o2."""
    for ink in (MARKER, *BLUES.values()):
        img, _ = _board(PAPER, ink)
        for v in (img, _tint(img, (1.0, 0.92, 0.8)), _tint(img, (0.8, 0.92, 1.0))):
            a, b = LaneDetector(RACE_O2), LaneDetector(RACE_Y2)
            for _ in range(5):
                da, db = a.detect(v), b.detect(v)
            assert b._hue_bands is None or all(h is None for h in b._hue_bands)
            assert (da.state is None) == (db.state is None)
            if da.state is not None:
                np.testing.assert_allclose(da.state.center_poly, db.state.center_poly)


def test_pink_paper_is_road_not_ink_and_wood_floor_still_dropped():
    img, _ = _board(PINKS["pink77"], MARKER)
    det = LaneDetector(RACE_Y2)
    bands = det.preprocess(img)[det.band_idx.ravel()]
    hsv = cv2.cvtColor(bands, cv2.COLOR_BGR2HSV)
    det._last_polarity = det.polarity = "dark_on_light"
    line, road = det._paint_masks(hsv, hsv)
    pb = np.all(bands == np.array(PINKS["pink77"], np.uint8), axis=2)
    assert (line > 0)[pb].mean() < 0.01 and (road > 0)[pb].mean() > 0.95
    # paper_guard on a pink board: wood floor beyond the board edge is still rejected
    off = _off_board(WOOD_FLOOR, shift=0.5, edge=0.3)
    off[np.all(off == PAPER, axis=2)] = PINKS["pink56"]
    start, _ = _board(PINKS["pink56"], MARKER)
    g = LaneDetector(RACE_Y2)
    for _ in range(5):
        g.detect(start)
    assert g.polarity == "dark_on_light" and g.detect(off).state is None


# ---------- S14y2: side-to-side gradient (093559: window light from one side) ----------
LAT = replace(CAND, guard_lat_win=0.5)
RACE_Y2G = replace(DetectorConfig.from_yaml(), **DetectorConfig.overrides(_CFG.format("s14y2g")))


def _side_far(img: np.ndarray, lo: float = 0.55) -> np.ndarray:
    """Window light on the right only: from the near rows (lit, neutral) to the far rows, the paper left
    of x = 0.5 W fades to `lo` x its brightness and turns warm (093559 f1500: 0.6-0.7, H 20-30)."""
    h = BASE.proc_h
    yt, yb = int(BASE.scan_top * h), int(BASE.scan_bottom * h)
    y = np.arange(h)[:, None]
    far = np.clip((yb - 12 - y) / ((yb - yt) * 0.6), 0, 1)
    x = np.arange(img.shape[1])[None, :] / img.shape[1]
    g = 1 - (1 - lo) * np.clip((0.8 - x) / 0.3, 0, 1) * far
    tint = 1 - (1 - np.array([0.75, 0.9, 1.0]))[None, None, :] * far[..., None]
    p = np.all(img == PAPER, axis=2)[..., None]
    return np.clip(img.astype(float) * np.where(p, tint, 1.0) * g[..., None], 0, 255).astype(np.uint8)


def test_lateral_level_default_off():
    c = DetectorConfig()
    assert c.guard_lat_win == 0.0 and c.guard_need_view == "off"
    assert RACE_Y2.guard_lat_win == 0.0 and RACE_Y2.guard_need_view == "off"
    assert RACE_Y2G.guard_lat_win > 0 and RACE_Y2G.guard_need_view == "stop"


@pytest.mark.parametrize("shift", [-0.6, -0.3, 0.0])
def test_side_lit_warm_far_paper_kept_with_lateral_level(shift):
    img = _side_far(paper_frame(BASE, centre_shift=shift)[0])
    assert _learnt(CAND).detect(img).guard_dropped                # the 093559 drop (band level only)
    d = _learnt(LAT).detect(img)
    assert d.state is not None and d.state.fallback_tier == 0 and not d.guard_dropped


def test_lateral_level_bounded_and_floor_still_dropped():
    img = _side_far(paper_frame(BASE)[0], lo=0.45)                # darker than guard_lat_floor allows
    assert _learnt(LAT).detect(img).state is None
    for edge in (0.3, 0.8):                                       # wood floor beyond the board edge
        assert _learnt(LAT).detect(_off_board(WOOD_FLOOR, shift=0.5, edge=edge)).state is None


def test_need_view_drops_a_centre_with_no_row_in_view():
    """094344 f287: a lane fitted on the curtain with its centre left of the image on every scan row
    passed the guard (nothing to judge); guard_need_view drops it ("stop": only while the tracker is stopped)."""
    img = paper_frame(BASE)[0]
    for cfg, stopped, kept in ((CAND, True, True), (replace(CAND, guard_need_view="always"), False, False),
                               (replace(CAND, guard_need_view="stop"), False, True),
                               (replace(CAND, guard_need_view="stop"), True, False)):
        det = _learnt(cfg)
        det.track_stopped = stopped
        d = det.detect(img)
        assert d.state is not None and det._centre_on_paper(d)
        d.state = replace(d.state, center_poly=np.array([0.0, -500.0]))   # centre far left of the image
        assert det._centre_on_paper(d) is kept
