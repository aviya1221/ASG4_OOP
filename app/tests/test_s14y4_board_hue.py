"""S14y4: learnt board hue on a coloured (pink corrugated-plastic) board. paper_guard learns the board hue over its
start-up frames when the bands read a coloured board; then guard_paper_hue rejects the grey tile floor past the
board (it passed by brightness, S14y3 Q4) and line_hue_learnt gates the blue-ink hue rule on the learnt hue
instead of the fixed 150..12 (a board read at H 14 lost blue ink, S14y3 Q1). Both keys off by default; white
boards learn nothing (race_default bit for bit). Texture: races/s14y3/pink_plastic.py (photo colours)."""
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from app.tests.synthetic_road import MARKER, PAPER, paper_frame
from app.tests.test_clutter_guard import WOOD_FLOOR, _off_board
from app.vision.lane_detector import DetectorConfig, LaneDetector

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "races" / "s14y3"))
from pink_plastic import BASE, Scene, hsv2bgr, plain, render   # noqa: E402

_CFG = "app/control/config/tuned_real_comp_crawl_{}.yaml"
RACE = replace(DetectorConfig.from_yaml(), **DetectorConfig.overrides(_CFG.format("s14y2g")))   # race_default
CAND = replace(DetectorConfig.from_yaml(), **DetectorConfig.overrides(_CFG.format("s14y4")))
START = 11                    # auto_frames (5, vote) + guard_ref_frames (5, references) + 1
TILES = {"cool": hsv2bgr(20, 61, 167), "warm": hsv2bgr(16, 79, 193), "lightgrey": hsv2bgr(20, 15, 200)}
BOARDS = {"pink_cool": hsv2bgr(176, 80, 235), "pink_warm": hsv2bgr(1, 110, 235), "pink_awb": hsv2bgr(176, 40, 235)}
BLUE150 = hsv2bgr(110, 150, 200)


def _noisy(img, seed):
    return np.clip(img + np.random.default_rng(seed).normal(0, 2.4, img.shape), 0, 255).astype(np.uint8)


def _board(paper, ink=MARKER):
    img, centre = paper_frame(BASE, centre_shift=0.3)
    img[np.all(img == MARKER, axis=2)] = ink
    img[np.all(img == PAPER, axis=2)] = paper
    return img, centre


def _started(cfg, start) -> LaneDetector:
    det = LaneDetector(cfg)
    for i in range(START):
        det.detect(_noisy(start, 100 + i))
    return det


def _err(d, centre, cfg):
    ys = d.rows.astype(float)
    return float(np.abs(np.polyval(d.state.center_poly, ys) - centre(ys)).max() / cfg.width_at(ys).min())


def test_defaults_off_and_race_default_untouched():
    c = DetectorConfig()
    assert c.guard_paper_hue == 0.0 and c.line_hue_learnt == 0.0 and c.guard_hue_rows == 1.0
    assert RACE.guard_paper_hue == 0.0 and RACE.line_hue_learnt == 0.0
    assert CAND.guard_paper_hue == 10 and CAND.line_hue_learnt == 15 and CAND.guard_hue_rows == 0.15
    for k in ("line_hue_delta", "guard_lat_win", "guard_need_view", "guard_warm_dark", "line_sat_delta"):
        assert getattr(CAND, k) == getattr(RACE, k)          # = race_default + the S14y4 keys only


@pytest.mark.parametrize("ink", [MARKER, BLUE150], ids=["black", "blue"])
def test_white_board_learns_nothing_and_is_race_default(ink):
    img, _ = paper_frame(BASE, centre_shift=0.3)
    img[np.all(img == MARKER, axis=2)] = ink
    warm = np.clip(img * np.array([0.8, 0.92, 1.0]), 0, 255).astype(np.uint8)    # warm-lit white paper
    for v in (img, warm):
        a, b = LaneDetector(RACE), LaneDetector(CAND)
        for i in range(START + 4):
            f = _noisy(v, 600 + i)
            da, db = a.detect(f), b.detect(f)
            assert (da.state is None) == (db.state is None)
            if da.state is not None:
                np.testing.assert_array_equal(da.state.center_poly, db.state.center_poly)
        assert b.board_hue is None


@pytest.mark.parametrize("board", list(BOARDS))
def test_pink_board_hue_learnt(board):
    det = _started(CAND, _board(BOARDS[board])[0])
    h = {"pink_cool": 176, "pink_warm": 1, "pink_awb": 176}[board]
    assert det.board_hue is not None and min(abs(det.board_hue - h), 180 - abs(det.board_hue - h)) < 2
    assert _started(RACE, _board(BOARDS[board])[0]).board_hue is None       # keys off: nothing learnt


@pytest.mark.parametrize("board", list(BOARDS))
@pytest.mark.parametrize("tile", list(TILES))
def test_grey_tile_past_a_pink_board_rejected(board, tile):
    """S14y3 Q4: the car facing off the pink board onto the lecturer's grey tile (0.71-0.85 x the board)."""
    for edge in (0.3, 0.8):
        off = _off_board(TILES[tile], shift=0.5, edge=edge)
        off[np.all(off == PAPER, axis=2)] = BOARDS[board]
        start = _board(BOARDS[board])[0]
        assert _started(RACE, start).detect(_noisy(off, 200)).state is not None      # the S14y3 gap
        assert _started(CAND, start).detect(_noisy(off, 200)).state is None


def test_wood_floor_past_a_pink_board_still_rejected():
    off = _off_board(WOOD_FLOOR, shift=0.5, edge=0.3)
    off[np.all(off == PAPER, axis=2)] = BOARDS["pink_cool"]
    assert _started(CAND, _board(BOARDS["pink_cool"])[0]).detect(_noisy(off, 200)).state is None


@pytest.mark.parametrize("ink", [MARKER, BLUE150], ids=["black", "blue"])
@pytest.mark.parametrize("h_to", [4, 8, 12, 14])
def test_warm_lamp_ahead_on_pink_kept(ink, h_to):
    """A lamp ahead pulls the far board towards salmon (H 4-14, S unchanged); the hue test judges only the
    nearest scan rows (guard_hue_rows), so the lane stays at tier 0."""
    import cv2
    img, centre = _board(BOARDS["pink_cool"], ink)
    lit = img.copy()
    y1 = int(BASE.scan_top * BASE.proc_h + 0.8 * (BASE.scan_bottom - BASE.scan_top) * BASE.proc_h)
    hsv = cv2.cvtColor(lit[:y1], cv2.COLOR_BGR2HSV)
    board = np.all(lit[:y1] == np.array(BOARDS["pink_cool"], np.uint8), axis=2)
    hsv[..., 0][board] = h_to
    lit[:y1] = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    det = _started(CAND, img)
    d = det.detect(_noisy(lit, 300))
    assert d.state is not None and d.state.fallback_tier == 0 and not d.guard_dropped
    if ink == MARKER:
        assert _err(d, centre, CAND) < 0.1


def _scene_run(cfg, sc: Scene):
    start, _ = render(plain(sc))
    det = _started(cfg, start)
    img, centre = render(sc)
    d = det.detect(img)
    return None if d.state is None else (d.state.fallback_tier, _err(d, centre, cfg))


@pytest.mark.parametrize("s", [55, 80])
def test_blue_ink_on_a_board_read_at_h14(s):
    """S14y3 Q1: board read at H 14 (salmon / warm AWB) is outside the fixed hue gate 150..12: blue S 150 lost
    from S 80; the learnt gate (H 14 +- 15) keeps the hue rule on."""
    sc = Scene(pink=(14, s, 235), ink=BLUE150)
    r = _scene_run(CAND, sc)
    assert r is not None and r[0] == 0 and r[1] < 0.15
    if s == 80:
        rd = _scene_run(RACE, sc)
        assert rd is None or rd[0] != 0 or rd[1] > 0.25


@pytest.mark.parametrize("sc", [Scene(flute_amp=0.12), Scene(glare=("rows", 0.6, 0.3, 0.95)),
                                Scene(glare=("cols", 0.3, 0.15, 0.95)), Scene(label=(0.9, 1.2, "along")),
                                Scene(edge=("far", 4.0)), Scene(pink=(1, 110, 235), flute_amp=0.06)],
                         ids=["flutes", "glare_near", "lamp_streak", "label", "far_edge", "warm_flutes"])
def test_pink_plastic_texture_kept(sc):
    """The S14y3 texture (flutes, glare to 0.95, label + barcode, far board edge): tier 0 as race_default."""
    r, rd = _scene_run(CAND, sc), _scene_run(RACE, sc)
    assert r is not None and r[0] == 0 and r[1] < 0.15
    assert rd is not None and abs(r[1] - rd[1]) < 0.02
