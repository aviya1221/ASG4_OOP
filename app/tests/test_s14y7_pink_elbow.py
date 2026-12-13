"""S14y7: sharp elbows and motion blur on the pink track (first car clip, 2026-12-13). Four keys, off by default:
dash_side_half (specks at the image side are not dashes), dash_next (a dash links to its nearest continuation only), chain_fit_tol
(the fitted centre keeps the nearest dashes) and blur_min_edge (a smeared frame with no dash chain gives nothing).
The clip shows people, so the frames are not in the repo: the geometry of f39 / f403 is used as numbers."""
from dataclasses import replace

import cv2
import numpy as np
import pytest

from app.tests.synthetic_road import paper_frame, paper_hairpin_frame
from app.tools import label_pink
from app.vision.lane_detector import DetectorConfig, LaneDetector

BASE = DetectorConfig.from_yaml()
_CFG = "app/control/config/tuned_real_comp_crawl_{}.yaml"
Y4 = DetectorConfig.overrides(_CFG.format("s14y4"))
Y7 = DetectorConfig.overrides(_CFG.format("s14y7"))
KEYS = {k: v for k, v in Y7.items() if k not in Y4}


def _det(**kw) -> LaneDetector:
    return LaneDetector(replace(BASE, polarity="dark_on_light", **kw))


def _nodes(*rows):
    """(y, x, ground heading deg, half length) -> `_dash_nodes` tuples for a camera model."""
    def make(det, model):
        cam = det.cam0.with_width_model(*model)
        out = []
        for y, x, ang, half in rows:
            X, Z = (float(v) for v in cam.to_ground(float(x), float(y)))
            out.append((y, x, X, Z, np.sin(np.radians(ang)), np.cos(np.radians(ang)), half, 5.0))
        return out
    return make


# f39: an elbow to the right, four dashes of the real centre line (y, x, heading, half length)
F39 = ((300, 337, 0, 0.20), (254, 335, 16, 0.19), (238, 361, 52, 0.18), (229, 400, 67, 0.29))
F39_MODEL = (1.77, 184.0)
# f403: near dash, its flat continuation (too flat for x(y)), and a piece of the far outer line behind the glare
F403 = ((323, 495, 77, 0.20), (306, 605, 78, 0.26), (257, 536, 84, 0.17))
F403_MODEL = (1.85, 179.0)


def _chain(det, nodes, model):
    det.detect(paper_frame(BASE)[0])                   # sets up the frame state (prior, rows)
    det._prior_at = lambda y: np.full_like(np.asarray(y, float), nodes[0][1])
    det._dash_nodes = lambda m: _nodes(*nodes)(det, m)
    return det._dash_chain(model)


def test_defaults_off_and_candidate_is_s14y4_plus_the_new_keys():
    c = DetectorConfig()
    assert (c.dash_side_half, c.dash_next, c.chain_fit_tol, c.blur_min_edge) == (0.0, 0.0, 0.0, 0.0)
    assert all(Y7[k] == v for k, v in Y4.items())
    assert set(KEYS) <= {"dash_side_half", "dash_next", "chain_fit_tol", "blur_min_edge", "dash_gap"}


def test_elbow_fit_keeps_the_nearest_dash():
    """f39: the robust parabola through all four dashes drops the nearest one and is > 0.5 lane widths off at the
    near row; with chain_fit_tol the far dashes go instead."""
    def near_error(**kw):
        det = _det(dash_gap=0.2, **kw)
        chain = _chain(det, F39, F39_MODEL)
        assert len(chain) == 12
        a, y0 = F39_MODEL
        w_at = lambda y: a * (np.asarray(y, float) - y0)  # noqa: E731
        if det.cfg.chain_fit_tol > 0:
            used, p = det._fit_chain(chain, w_at, F39_MODEL)
            assert 6 <= len(used) < 12
        else:
            from app.vision.lane_detector import W_CENTRE, _fit
            p = _fit(np.array([(y, x, W_CENTRE) for y, x in chain], float), w_at, (BASE.vp_x, BASE.vp_y))
        return label_pink.line_dist(np.array([[np.polyval(p, 335.0), 335.0]]), label_pink.CENTRE[39])[0]
    assert near_error() > 0.5
    assert near_error(chain_fit_tol=Y7["chain_fit_tol"]) < 0.15


def test_chain_does_not_jump_past_a_flat_dash():
    """f403: the next dash is too flat to follow, so the chain ends; it used to jump to the far outer line."""
    off = _chain(_det(), F403, F403_MODEL)
    on = _chain(_det(**KEYS), F403, F403_MODEL)
    assert any(abs(y - 257) < 1 for y, _ in off)
    assert on == []


@pytest.mark.parametrize("radius", [1.2, 1.5, 2.0])
@pytest.mark.parametrize("x0", [-0.3, 0.0, 0.3])
def test_hairpin_still_right_with_the_candidate_keys(radius, x0):
    """The S9d hairpins: near row within the S9d limit, mid row no worse than 0.1 lane widths."""
    img, centre = paper_hairpin_frame(BASE, radius=radius, x0=x0, k_scale=0.6)
    d = _det(**KEYS).detect(img)
    ys = np.array([BASE.near_row, BASE.mid_row])
    w = 0.6 * BASE.k_width * (ys - BASE.vp_y)
    e = np.abs(np.polyval(d.state.center_poly, ys) - centre(ys)) / w
    assert e[0] < 0.06 and e[1] < 0.1


@pytest.mark.parametrize("dash_len, gap_len", [(0.4, 0.08), (0.3, 0.05)])
def test_broken_solid_line_is_still_not_a_chain(dash_len, gap_len):
    """dash_gap is lower in the candidate: a solid line with small breaks must still not read as dashes."""
    img, _ = paper_hairpin_frame(BASE, k_scale=0.6, dash_len=dash_len, gap_len=gap_len)
    det = _det(**KEYS)
    assert det._dash_chain(det.detect(img).width_model) == []


def test_specks_are_not_dashes():
    """Marker specks (f143: crumbs at the image border) make a chain without dash_side_half, none with it."""
    img, _ = paper_frame(BASE, lines=(True, False, True))
    for y, x in ((330, 2), (312, 2), (296, 2)):
        cv2.ellipse(img, (x, y), (3, 4), 0, 0, 360, (20, 20, 20), -1)
    off, on = _det(), _det(dash_side_half=Y7["dash_side_half"])
    assert len(off._dash_chain(off.detect(img).width_model)) >= 6
    assert on._dash_chain(on.detect(img).width_model) == []


def test_smeared_frame_without_dashes_gives_no_lane():
    """f793: the car turns fast, the dashes fade, a smeared line is all that is left."""
    img, _ = paper_frame(BASE, lines=(True, False, True))
    smeared = cv2.blur(img, (61, 1))
    smeared = cv2.addWeighted(smeared, 0.5, np.full_like(img, 200), 0.5, 0)
    key = {"blur_min_edge": Y7["blur_min_edge"]}
    sharp_off, sharp_on = _det().detect(img), _det(**key).detect(img)
    np.testing.assert_array_equal(sharp_off.state.center_poly, sharp_on.state.center_poly)
    d = _det(**key)
    assert d.detect(smeared).state is None and d._edge_step < Y7["blur_min_edge"]


def test_labels_score():
    """The scoring itself: the label on itself is right, one lane beside it is wrong, hidden = any centre in view."""
    labels = label_pink.build()["frames"]
    assert 30 <= len(labels) <= 50
    straight = {"hidden": False, "centre": [(320, 340), (320, 230)]}
    assert label_pink.score(np.array([0.0, 320.0]), straight)["kind"] == "ok"
    assert label_pink.score(np.array([1.78, 320.0 - 1.78 * 185]), straight)["kind"] == "wrong"
    assert label_pink.score(None, straight)["kind"] == "miss"
    hidden = {"hidden": True, "centre": None}
    assert label_pink.score(None, hidden)["kind"] == "right"
    assert label_pink.score(np.array([0.0, 320.0]), hidden)["kind"] == "false"
    assert label_pink.score(np.array([0.0, 900.0]), hidden)["kind"] == "right"
