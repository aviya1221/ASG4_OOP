"""S9d: the dash chain on the hand-drawn paper mat (sharp bends and hairpins)."""
from dataclasses import replace

import numpy as np
import pytest

from app.tests.synthetic_road import paper_frame, paper_hairpin_frame, road_frame
from app.vision.lane_detector import DetectorConfig, LaneDetector

BASE = DetectorConfig.from_yaml()
K_LOW = 0.6          # the S9c clips: camera lower than the nominal one (k 1.3-1.8 vs 2.47)


def _det(**kw) -> LaneDetector:
    return LaneDetector(replace(BASE, polarity="dark_on_light", **kw))


@pytest.mark.parametrize("radius", [1.2, 1.5, 2.0])
@pytest.mark.parametrize("x0", [-0.3, 0.0, 0.3])
def test_hairpin_chain_is_the_centre_line(radius, x0):
    """Every chained point lies on the dashed centre (not on an edge, not on the return leg),
    and the fitted centre is right at the near and mid rows."""
    img, centre = paper_hairpin_frame(BASE, radius=radius, x0=x0, k_scale=K_LOW)
    det = _det()
    d = det.detect(img)
    a, y0 = d.width_model
    chain = np.array(det._dash_chain(d.width_model))
    assert len(chain) >= 6                       # >= 2 dashes, 3 points each
    # distance to the drawn centre (near the apex the centre runs along the rows, so an x error
    # on the row would overstate it)
    line = centre.polyline
    dist = np.hypot(chain[:, 1, None] - line[None, :, 0], chain[:, 0, None] - line[None, :, 1]).min(axis=1)
    assert np.max(dist / (a * (chain[:, 0] - y0))) < 0.1
    ys = np.array([BASE.near_row, BASE.mid_row])
    w = K_LOW * BASE.k_width * (ys - BASE.vp_y)
    assert np.max(np.abs(np.polyval(d.state.center_poly, ys) - centre(ys)) / w) < 0.06


@pytest.mark.parametrize("dash_len, gap_len", [(0.4, 0.08), (0.3, 0.05)])
def test_broken_solid_line_is_not_a_chain(dash_len, gap_len):
    """A hand-drawn solid line with small breaks is not a dashed line: its pieces never chain
    (the dilation merges them, or the gap rule rejects the link)."""
    img, _ = paper_hairpin_frame(BASE, k_scale=K_LOW, dash_len=dash_len, gap_len=gap_len)
    det = _det()
    d = det.detect(img)
    assert det._dash_chain(d.width_model) == []


def test_chain_on_and_off_agree_on_straight_paper():
    """On a straight paper frame the chain and the S9c three-line result are both right."""
    img, centre = paper_frame(BASE, centre_shift=0.2)
    ys = np.array([BASE.near_row, BASE.mid_row, BASE.far_row])
    w = BASE.k_width * (ys - BASE.vp_y)
    on, off = _det().detect(img).state, _det(dash_chain=False).detect(img).state
    for s in (on, off):
        assert np.max(np.abs(np.polyval(s.center_poly, ys) - centre(ys)) / w) < 0.03


def test_dark_mat_ignores_dash_chain():
    """light_on_dark never runs the chain: same detections with it on or off."""
    img, _ = road_frame(BASE, centre_shift=0.2)
    a = LaneDetector(replace(BASE, polarity="light_on_dark")).detect(img)
    b = LaneDetector(replace(BASE, polarity="light_on_dark", dash_chain=False)).detect(img)
    np.testing.assert_array_equal(a.center_pts, b.center_pts)
