"""S14y9: the tight right U-turns of the pink track (drive 2026-12-13 13:17). Off by default: dash_turn (a chain that goes
on with steps too flat for x(y) is a hard turn), dash_elbow (the nearest dash ahead may be turned further) and
far_sat (the filter gate compares the far row clipped at full lock). The frames show people, so their geometry is used."""
from dataclasses import replace

import numpy as np
import pytest

from app.tests.synthetic_road import paper_frame
from app.tests.test_s14y7_pink_elbow import BASE, Y7, _CFG, _det, _nodes
from app.vision.lane_detector import DetectorConfig
from app.vision.lane_filter import LaneFilter
from app.vision.lane_state import LaneState

# f1494: two steep dashes, the true next dash turned 72 deg more, a flat one after it, a piece of the outer line
F1494 = ((337, 261, 150, 0.09), (286, 248, 144, 0.11), (260, 256, 38, 0.07), (250, 289, 66, 0.13), (237, 181, 125, 0.05))
M1494 = (0.61 * 2.47, 164.0)


def _mirror(nodes):
    return tuple((y, 640 - x, 180 - a, h) for y, x, a, h in nodes)


def _chain(nodes, model, **kw):
    det = _det(**{k: v for k, v in Y7.items() if k in ("dash_gap", "dash_next", "chain_fit_tol")}, **kw)
    det.detect(paper_frame(BASE)[0])
    det._turn_tail = None
    det._prior_at = lambda y: np.full_like(np.asarray(y, float), nodes[0][1])
    det._dash_nodes = lambda m: _nodes(*nodes)(det, m)
    return det, det._dash_chain(model)


def test_defaults_are_off():
    c = DetectorConfig()
    assert (c.dash_turn, c.dash_elbow, c.far_sat) == (False, 0.0, 0.0)


@pytest.mark.parametrize("flip", [False, True])
def test_elbow_takes_the_next_dash_not_the_outer_line(flip):
    nodes, far = (_mirror(F1494), 640 - 181) if flip else (F1494, 181)
    _, old = _chain(nodes, M1494)
    assert far in [x for _, x in old]                         # before: jumps to the outer line
    det, new = _chain(nodes, M1494, dash_elbow=60.0)
    xs = [x for _, x in new]
    assert far not in xs and nodes[2][1] in xs


@pytest.mark.parametrize("flip", [False, True])
def test_flat_continuation_is_a_hard_turn_to_its_side(flip):
    nodes = ((330, 300, 72, 0.15), (318, 400, 80, 0.15), (312, 520, 85, 0.15))
    nodes, side = (_mirror(nodes), -1.0) if flip else (nodes, 1.0)
    _, old = _chain(nodes, (2.0, 179.3))
    assert old == []                                           # before: no chain, the outer line was taken
    det, new = _chain(nodes, (2.0, 179.3), dash_turn=True)
    assert len(new) >= 1 and det._turn_tail[2] == side and det._turn_tail[3] >= 1
    p = det._turn_poly(np.array([0.0, 0.0, nodes[0][1]]), new)
    e_far = (np.polyval(p, BASE.far_row) - BASE.cam_x) / (2.0 * (BASE.far_row - 179.3))
    assert side * e_far > 1.6                                  # full lock, to the side the dashes go
    assert abs(np.polyval(p, BASE.near_row) - nodes[0][1]) < 40  # the near row stays at the nearest dash


def _state(near, mid, far, t=0.0, w=240.0):
    ys = [BASE.near_row, BASE.mid_row, BASE.far_row]
    return LaneState(t=t, center_poly=np.polyfit(ys, [near, mid, far], 2), left_poly=None, right_poly=None, lane_width=w,
                     lateral_err=0.0, heading_err=0.0, curvature_ahead=(0.0, 0.0, 0.0), visible=(False, True, False),
                     fallback_tier=0, confidence=0.8)


def test_gate_ignores_the_far_row_past_full_lock_only():
    w_far = 240.0 * (BASE.far_row - BASE.vp_y) / (BASE.near_row - BASE.vp_y)
    at = lambda e: BASE.cam_x + e * w_far  # noqa: E731

    def accepted(sat, e0, e1, near=330.0):
        f = LaneFilter(replace(BASE, far_sat=sat))
        f.update(_state(330, 360, at(e0)), 0.0)
        return f.update(_state(near, 360, at(e1), 0.04), 0.04).fallback_tier == 0

    assert not accepted(0.0, 2.0, 4.4) and accepted(1.6, 2.0, 4.4)      # the same hard turn
    assert not accepted(1.6, -2.0, 2.0)                                  # another side is still a jump
    assert not accepted(1.6, 2.0, 4.4, near=480.0)                       # the near row gates as before
    assert accepted(0.0, 0.2, 0.5) == accepted(1.6, 0.2, 0.5) is True
