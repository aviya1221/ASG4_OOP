"""S14g8 detector.guard_board_edge: a centre whose nearest in-view scan rows lie past the board's edge
(_board_top) fails _centre_on_paper, even when the floor there passes the paper test (grey floor)."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from app.vision.lane_detector import DetectorConfig, LaneDetector

CFG = Path("app/control/config")


def _det(**kw) -> LaneDetector:
    d = LaneDetector(replace(DetectorConfig.from_yaml(), paper_guard=True, board_edge=True, **kw))
    n, W, nb = len(d.rows), d.cfg.proc_w, d.band_idx.shape[1]
    # every band pixel paper (a grey floor that passes the brightness test), no line pixels
    pcum = np.tile(np.arange(W + 1) * nb, (n, 1))
    d._guard_cum = (pcum, np.zeros_like(pcum))
    d._bright_cum = None
    return d


def _lane(det: LaneDetector, x_near: float, x_far: float) -> SimpleNamespace:
    """A straight centre from x_near at the nearest scan row to x_far at the farthest, lane width 100 px there."""
    r = det.rows.astype(float)
    poly = np.polyfit([r[0], r[-1]], [x_near, x_far], 1)
    a = 100.0 / (r[0] - det.cfg.vp_y)
    return SimpleNamespace(width_model=(a, det.cfg.vp_y), state=SimpleNamespace(center_poly=poly))


def _top(det: LaneDetector, x_from: int) -> np.ndarray:
    """Board everywhere left of x_from; right of it the columns have no board (floor from the bottom up)."""
    y0, y1 = int(det.band_idx.min()), int(det.band_idx.max()) + 1
    top = np.full(det.cfg.proc_w, y0)
    top[x_from:] = y1
    return top


def test_off_by_default_and_configs():
    assert DetectorConfig().guard_board_edge is False
    assert DetectorConfig.overrides(CFG / "tuned_real_comp_crawl_s14g6.yaml").get("guard_board_edge") is None
    o = DetectorConfig.overrides(CFG / "tuned_real_comp_crawl_s14g8.yaml")
    assert o["guard_board_edge"] is True and o["board_edge_rel"] is True


def test_centre_past_the_edge_fails_only_with_the_key():
    on, off = _det(guard_board_edge=True), _det()
    for d in (on, off):
        d._board_top = _top(d, 400)
    lane = _lane(on, 520, 450)                    # 113432 f1845-like: centre out on the floor right of the board
    assert off._centre_on_paper(lane) is True     # grey floor passes the paper test
    assert on._centre_on_paper(lane) is False


def test_centre_on_the_board_passes():
    d = _det(guard_board_edge=True)
    d._board_top = _top(d, 400)
    assert d._centre_on_paper(_lane(d, 250, 320)) is True


def test_only_far_rows_past_the_edge_passes():
    """a bend whose fitted centre runs past the board's far edge in the far rows: near rows on the board"""
    d = _det(guard_board_edge=True)
    y0 = int(d.band_idx.min())
    far = d.rows[len(d.rows) // 2 + 1]            # board ends above this row everywhere
    d._board_top = np.full(d.cfg.proc_w, int(far))
    assert int(far) > y0
    assert d._centre_on_paper(_lane(d, 300, 330)) is True


def test_no_board_top_changes_nothing():
    d = _det(guard_board_edge=True)
    d._board_top = None
    assert d._centre_on_paper(_lane(d, 520, 450)) is True
