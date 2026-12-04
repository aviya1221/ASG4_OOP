"""S13d-b: race-day clutter guard (`paper_guard`, dark_on_light only). A detection whose road
centre does not lie on the paper is dropped, so the filter holds instead of locking onto the
floor beyond the board edge (S13d: ~10 % of hold-out frames). The guard must not drop the
normal paper-mat detections, and must fall back to brightness only when the paper itself
reads warm (a warm room light)."""
from dataclasses import replace

import cv2
import numpy as np

from app.tests.synthetic_road import MARKER, PAPER, paper_frame
from app.vision.lane_detector import DetectorConfig, LaneDetector

BASE = replace(DetectorConfig.from_yaml(), polarity="dark_on_light")
BRIGHT_FLOOR = (150, 185, 215)      # BGR: beige floor, V 215 = 0.9 x the paper: passes brightness


def _det(guard: bool, **kw) -> LaneDetector:
    return LaneDetector(replace(BASE, paper_guard=guard, **kw))


def _started(guard: bool) -> LaneDetector:
    """A detector that has seen the board for the first frames (the car starts on it), so the
    paper colour is learnt before it faces the floor."""
    det = _det(guard)
    img, _ = paper_frame(BASE)
    for _ in range(det.cfg.guard_ref_frames):
        det.detect(img)
    return det


def _off_board(floor) -> np.ndarray:
    """Car facing off the board: a paper strip with the board's left edge line on the left,
    `floor` beyond it, and dark marks on the floor where the road centre would be."""
    c = BASE
    img, centre = paper_frame(c, centre_shift=0.0)
    k = c.k_width
    for y in range(int(c.vp_y) + 4, c.proc_h):
        w = k * (y - c.vp_y)
        x_floor = int(round(centre(y) - 0.8 * w))       # board edge just right of the left edge line
        img[y, max(x_floor, 0):] = floor
        if (y // 24) % 2 == 0:                          # floor marks, dash-like, at the centre
            x = centre(y)
            half = max(1.0, 0.03 * w)
            cv2.line(img, (int(round(x - half)), y), (int(round(x + half)), y), MARKER, 1)
    return img


def test_guard_keeps_normal_paper_detection():
    for shift in (0.0, -0.3, 0.3):
        img, _ = paper_frame(BASE, centre_shift=shift)
        on, off = _det(True).detect(img), _det(False).detect(img)
        assert on.state is not None and on.state.fallback_tier == 0
        assert np.allclose(on.state.center_poly, off.state.center_poly)


def test_guard_drops_centre_on_bright_warm_floor():
    img = _off_board(BRIGHT_FLOOR)
    off = _started(False).detect(img).state
    assert off is not None                               # without the guard: a false lock
    assert _started(True).detect(img).state is None


def test_warm_test_dropped_when_the_paper_is_warm():
    """Paper under a warm light reads warm itself: the warm test would call it floor, so after
    the reference frames only brightness is used and the normal detection survives."""
    img, _ = paper_frame(BASE, centre_shift=0.0)
    warm = img.copy()
    paper = np.all(img == PAPER, axis=2)
    warm[paper] = (170, 205, 235)                        # cream: hue ~20, S ~70
    det = _det(True)
    states = [det.detect(warm).state for _ in range(det.cfg.guard_ref_frames + 1)]
    assert det._paper_ref is not None
    assert states[-1] is not None and states[-1].fallback_tier == 0


def test_guard_off_by_default_and_reset_relearns():
    assert DetectorConfig().paper_guard is False
    det = _started(True)
    assert det._paper_ref is not None
    det.reset()
    assert det._paper_ref is None and det._paper_refs == []
