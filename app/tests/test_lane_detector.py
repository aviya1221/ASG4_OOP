"""Unit tests for the image-space road detector on synthetic frames (no data needed)."""
import numpy as np
import pytest

from app.tests.synthetic_road import ASPHALT, road_frame
from app.vision.lane_detector import DetectorConfig, LaneDetector


@pytest.fixture(scope="module")
def det():
    return LaneDetector(DetectorConfig.from_yaml())


def centre_err(det, state, centre):
    ys = np.array([det.cfg.near_row, det.cfg.mid_row, det.cfg.far_row])
    return np.max(np.abs(np.polyval(state.center_poly, ys) - centre(ys)) / det.cfg.width_at(ys))


def test_centred_straight_road(det):
    img, centre = road_frame(det.cfg)
    s = det.detect(img).state
    assert s is not None
    assert s.fallback_tier == 0
    assert s.visible == (True, True, True)
    assert centre_err(det, s, centre) < 0.03


@pytest.mark.parametrize("shift", [-0.4, -0.2, 0.2, 0.4])
def test_lateral_error_sign_and_size(det, shift):
    img, centre = road_frame(det.cfg, centre_shift=shift)
    s = det.detect(img).state
    assert s is not None
    expected = (centre(det.cfg.near_row) - det.cfg.cam_x) / det.cfg.width_at(det.cfg.near_row)
    assert s.lateral_err == pytest.approx(expected, abs=0.04)
    assert np.sign(s.lateral_err) == np.sign(shift)


def test_one_edge_only_uses_width_model(det):
    img, centre = road_frame(det.cfg, centre_shift=-0.3, lines=(False, False, True))
    s = det.detect(img).state
    assert s is not None
    assert s.fallback_tier == 1
    assert s.visible == (False, False, True)
    assert centre_err(det, s, centre) < 0.10


def test_centre_line_only(det):
    img, centre = road_frame(det.cfg, centre_shift=0.1, lines=(False, True, False))
    s = det.detect(img).state
    assert s is not None
    assert s.visible[1]
    assert centre_err(det, s, centre) < 0.05


def test_no_lines_gives_no_state(det):
    img = np.full((det.cfg.proc_h, det.cfg.proc_w, 3), ASPHALT, np.uint8)
    d = det.detect(img)
    assert d.state is None
    assert len(d.center_pts) == 0


def test_full_resolution_input_and_speed(det):
    img, centre = road_frame(det.cfg, size=(1920, 1080))
    det.detect(img)
    times = [det.detect(img).ms for _ in range(20)]
    s = det.detect(img).state
    assert centre_err(det, s, centre) < 0.04
    assert np.median(times) <= 15.0
