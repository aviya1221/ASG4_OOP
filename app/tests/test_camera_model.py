"""CameraModel and BEV projection (stage 3b, S7)."""
import numpy as np
import pytest

from app.tests.synthetic_road import road_frame
from app.vision.bev import BevProjector
from app.vision.camera_model import CameraModel
from app.vision.lane_detector import DetectorConfig, LaneDetector


@pytest.fixture(scope="module")
def cfg():
    return DetectorConfig.from_yaml()


@pytest.fixture(scope="module")
def cam(cfg):
    return CameraModel.from_detector(cfg)


def test_nominal_camera_reproduces_real_yaml_width_model(cfg, cam):
    assert cam.horizon_y == pytest.approx(cfg.vp_y, abs=1e-6)
    ys = np.array([210.0, 260.0, 320.0, 355.0])
    assert cam.width_px(ys) == pytest.approx(cfg.width_at(ys), rel=1e-9)
    # one lane on the ground really is one lane width wide in the image
    for y in ys:
        X, Z = cam.to_ground(cam.cx, y)
        x1, _ = cam.to_image(X + cam.lane_width, Z)
        assert x1 - cam.cx == pytest.approx(cfg.width_at(y), rel=1e-6)
    assert abs(np.degrees(cam.pitch)) < 1.0      # the camera is close to level


def test_round_trip(cam):
    x = np.array([10.0, 200.0, 320.0, 630.0])
    y = np.array([200.0, 250.0, 300.0, 359.0])
    X, Z = cam.to_ground(x, y)
    assert (Z > 0).all()
    x2, y2 = cam.to_image(X, Z)
    assert x2 == pytest.approx(x) and y2 == pytest.approx(y)


def test_lateral_error_does_not_depend_on_fov(cfg):
    """BEV lateral distance = image offset / lane width at that row, whatever the focal length."""
    for hfov in (95.0, 120.0, 145.0):
        c = CameraModel.from_detector(cfg, hfov_deg=hfov)
        X, _ = c.to_ground(c.cx + 50.0, 300.0)
        assert X == pytest.approx(50.0 / cfg.width_at(300.0), rel=1e-6)


def test_width_model_moves_the_horizon(cam):
    c2 = cam.with_width_model(2.0, 165.0)
    assert c2.horizon_y == pytest.approx(165.0)
    assert c2.width_slope == pytest.approx(2.0)
    assert c2.pitch > cam.pitch


@pytest.mark.parametrize("shift", [-0.6, 0.0, 0.5])
def test_bev_state_of_straight_road(cfg, shift):
    img, _ = road_frame(cfg, centre_shift=shift)
    det = LaneDetector(cfg).detect(img)
    bp = BevProjector(cfg)
    for b in (bp.from_detection(det), bp.from_state(det.state, det)):
        assert b.space == "bev"
        assert b.lane_width == 1.0
        assert b.lateral_err == pytest.approx(shift, abs=0.06)
        assert abs(np.degrees(b.heading_err)) < 6.0 or shift != 0.0
        assert np.abs(b.curvature_ahead).max() < 0.1
        assert b.lateral_err == pytest.approx(det.state.lateral_err, abs=0.06)
    s = bp.sanity_check(det)
    assert s.ok is True and s.angle < 0.05 and s.width_err < 0.1


def test_heading_sign_matches_image(cfg):
    img, _ = road_frame(cfg, slope=-0.4)    # centre moves right going up the image
    det = LaneDetector(cfg).detect(img)
    b = BevProjector(cfg).from_detection(det)
    assert det.state.heading_err > 0 and b.heading_err > 0


def test_sanity_fails_with_wrong_pitch(cfg):
    img, _ = road_frame(cfg)
    det = LaneDetector(cfg).detect(img)
    wrong = CameraModel.from_detector(cfg).with_width_model(cfg.k_width, cfg.vp_y + 25.0)
    s = BevProjector(cfg, cam=wrong, per_frame_pitch=False).sanity_check(det)
    assert s.ok is False


def test_sanity_untestable_with_one_line(cfg):
    img, _ = road_frame(cfg, lines=(False, True, False))
    det = LaneDetector(cfg).detect(img)
    assert BevProjector(cfg).sanity_check(det).ok is None
    assert BevProjector(cfg).sanity_check(None).ok is None


def test_from_state_none_and_bev_passthrough(cfg):
    bp = BevProjector(cfg)
    assert bp.from_state(None) is None
    img, _ = road_frame(cfg)
    det = LaneDetector(cfg).detect(img)
    b = bp.from_detection(det)
    assert bp.from_state(b) is b
