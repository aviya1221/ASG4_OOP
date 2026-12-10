"""S14g7 detector.board_edge_rel: columns that are floor from the image bottom up, judged against the paper and
floor levels measured at the clear paper -> floor step in the same frame."""
from dataclasses import replace
from pathlib import Path

import numpy as np

from app.vision.lane_detector import DetectorConfig, LaneDetector

CFG = Path("app/control/config")
H, W, Y0 = 150, 640, 200


def _det(**kw) -> LaneDetector:
    return LaneDetector(replace(DetectorConfig.from_yaml(), board_edge=True, **kw))


def _roi(v: np.ndarray) -> np.ndarray:
    hsv = np.zeros((H, W, 3), np.uint8)
    hsv[..., 1] = 5
    hsv[..., 2] = np.clip(v, 0, 255).astype(np.uint8)
    return hsv


def _frame() -> np.ndarray:
    """113432-like: paper 150 on the left with its edge at row 60 (floor 100 above), floor 100 from the bottom
    up on the right (0.67 x paper: above board_edge_col 0.6 x p90, so the S14g5 guard keeps it as board)."""
    v = np.full((H, W), 150.0)
    v[:60, :320] = 100
    v[:, 320:] = 100
    return v


def test_off_by_default_and_configs():
    assert DetectorConfig().board_edge_rel is False
    assert DetectorConfig.overrides(CFG / "tuned_real_comp_crawl_s14g6.yaml").get("board_edge_rel") is None
    assert DetectorConfig.overrides(CFG / "tuned_real_comp_crawl_s14g7.yaml")["board_edge_rel"] is True


def test_floor_from_the_bottom_next_to_the_step_is_no_board():
    v, line = _frame(), np.zeros((H, W), np.uint8)
    assert np.all(_det()._board_edge(_roi(v), line, Y0)[360:] == Y0)            # S14g5: kept as board
    top = _det(board_edge_rel=True)._board_edge(_roi(v), line, Y0)
    assert np.all(top[340:] == Y0 + H)
    assert np.all(np.abs(top[20:300] - (Y0 + 60)) <= 2)                       # the step itself unchanged


def test_vignetted_corner_away_from_the_step_is_kept():
    v, line = _frame(), np.zeros((H, W), np.uint8)
    v[:60, :320] = 150                                                          # no step on the left ...
    v[:60, 100:320] = 100                                                       # ... only from x 100
    v[:, :30] = 115                                                             # dark image corner, paper
    top = _det(board_edge_rel=True)._board_edge(_roi(v), line, Y0)
    assert np.all(top[:20] < Y0 + H)
    assert np.all(top[360:] == Y0 + H)


def test_no_step_in_the_frame_changes_nothing():
    v = np.full((H, W), 150.0)
    v[:, 320:] = 100                                                            # floor from the bottom, no step
    line = np.zeros((H, W), np.uint8)
    a = _det()._board_edge(_roi(v), line, Y0)
    b = _det(board_edge_rel=True)._board_edge(_roi(v), line, Y0)
    assert np.array_equal(a, b)
