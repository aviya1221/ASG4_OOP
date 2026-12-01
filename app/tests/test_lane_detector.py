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


def _near_dash_frame(cfg, edges=(True, False)):
    """Straight road; the centre line is drawn as one long dash over the 7 nearest scan rows
    (y >= 280: 0.27 lane widths of ground, as one 10 cm dash looks in the sim) plus short
    far dashes. `edges` = (left, right) edge lines drawn solid."""
    import cv2

    from app.tests.synthetic_road import WHITE
    img, centre = road_frame(cfg, lines=(edges[0], False, edges[1]))
    for y in range(int(cfg.vp_y) + 4, cfg.proc_h):
        if y >= 280 or (y // 12) % 2 == 0 and y < 255:
            x, half = centre(y), max(1.0, 0.03 * cfg.width_at(y))
            cv2.line(img, (int(round(x - half)), y), (int(round(x + half)), y), WHITE, 1)
    return img, centre


def test_near_dash_is_not_a_solid_edge(det):
    """S8b: a chain over >= 6 scan rows was called a solid line (an edge, never the centre)
    by row count alone; near the car one dash spans 7 rows. It must stay a centre candidate,
    while the real solid edge in the same frame is still typed as one."""
    from app.vision.lane_detector import TYPE_C
    img, centre = _near_dash_frame(det.cfg)
    d = det.detect(img)
    near = [i for i, y in enumerate(d.rows) if y >= 280]
    for i in near:
        r = d.runs[i]
        k = int(np.abs(r[:, 0] - centre(d.rows[i])).argmin())
        assert r[k, 2] != TYPE_C, f"row {d.rows[i]}: the near dash was typed as a solid edge"
    from app.vision.lane_detector import TYPE_L
    edge = [r[k, 2] for i, r in enumerate(d.runs) for k in range(len(r))
            if r[k, 0] < centre(d.rows[i]) - 0.5 * det.cfg.width_at(d.rows[i])]
    assert len(edge) >= 8 and all(t in (TYPE_C, TYPE_L) for t in edge), "the solid left edge lost its type"
    assert d.state is not None and centre_err(det, d.state, centre) < 0.1
