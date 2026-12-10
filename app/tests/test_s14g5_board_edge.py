"""S14g5 detector.board_edge: per column, where the board ends (paper -> floor step that stays)."""
from dataclasses import replace
from pathlib import Path

import numpy as np

from app.vision.lane_detector import DetectorConfig, LaneDetector

CFG = Path("app/control/config")
H, W, Y0 = 150, 640, 200


def _det(**kw) -> LaneDetector:
    return LaneDetector(replace(DetectorConfig.from_yaml(), board_edge=True, **kw))


def _roi(v: np.ndarray) -> np.ndarray:
    """HSV scan region with V per (row, col), neutral paper (H 0, S 5)."""
    hsv = np.zeros((H, W, 3), np.uint8)
    hsv[..., 1] = 5
    hsv[..., 2] = np.clip(v, 0, 255).astype(np.uint8)
    return hsv


def test_off_by_default_and_configs():
    assert DetectorConfig().board_edge is False
    assert DetectorConfig.overrides(CFG / "tuned_real_comp_crawl_s14g3.yaml").get("board_edge") is None
    assert DetectorConfig.overrides(CFG / "tuned_real_comp_crawl_s14g5.yaml")["board_edge"] is True


def test_step_found_per_column():
    v = np.full((H, W), 220.0)
    v[:60, :320] = 150                        # floor past the board on the left half (0.68 x paper)
    top = _det()._board_edge(_roi(v), np.zeros((H, W), np.uint8), Y0)
    assert np.all(np.abs(top[20:300] - (Y0 + 60)) <= 2)
    assert np.all(top[340:] == Y0)            # right half: board up to the top of the scan region


def test_gradual_shading_is_not_an_edge():
    rows = np.linspace(150, 230, H)[:, None]  # window light: far paper 0.65 x near, smoothly
    top = _det()._board_edge(_roi(np.repeat(rows, W, axis=1)), np.zeros((H, W), np.uint8), Y0)
    assert np.all(top == Y0)


def test_ink_line_is_skipped():
    v = np.full((H, W), 220.0)
    line = np.zeros((H, W), np.uint8)
    v[70:76] = 40                              # a drawn line across the board: a dip, not a step
    line[70:76] = 255
    top = _det()._board_edge(_roi(v), line, Y0)
    assert np.all(top == Y0)
    v[:40] = 150                               # ... with the real edge beyond it
    top = _det()._board_edge(_roi(v), line, Y0)
    assert np.all(np.abs(top[10:-10] - (Y0 + 40)) <= 2)


def test_ink_at_the_car_is_board_and_dark_bottom_is_not():
    v = np.full((H, W), 220.0)
    line = np.zeros((H, W), np.uint8)
    v[110:, 300:340] = 30                      # a dash right in front of the car covers the bottom rows
    line[110:, 300:340] = 255
    v[:, 500:] = 90                            # floor at the car on the right (car at the board edge)
    top = _det()._board_edge(_roi(v), line, Y0)
    assert np.all(top[300:340] == Y0)
    assert np.all(top[520:] == Y0 + H)


def test_seam_column_takes_the_neighbours_edge_and_narrow_spikes_go():
    v = np.full((H, W), 220.0)
    line = np.zeros((H, W), np.uint8)
    v[:60] = 150                               # floor past the board across the whole width
    v[:, 400:416] = 40                         # a floor seam running up the image: ink in every row
    line[:, 400:416] = 255
    v[60:100, 100:110] = 140                   # a narrow dark smear on the board (10 px): no edge
    top = _det()._board_edge(_roi(v), line, Y0)
    assert np.all(np.abs(top[390:430] - (Y0 + 60)) <= 2)
    assert np.all(np.abs(top[90:120] - (Y0 + 60)) <= 2)
