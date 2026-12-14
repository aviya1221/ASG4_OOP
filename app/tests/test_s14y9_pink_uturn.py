"""S14y9: the tight right U-turns of the pink track (drive 2026-12-13 13:17). Off by default: dash_turn (a chain that goes
on with steps too flat for x(y) is a hard turn), dash_elbow (the nearest dash ahead may be turned further) and
far_sat (the filter gate compares the far row clipped at full lock). The frames show people, so their geometry is used."""
from dataclasses import replace

import numpy as np
import pytest

from app.tests.synthetic_road import paper_frame
from app.tests.test_s14y7_pink_elbow import BASE, Y7, _CFG, _det, _nodes
from app.tests.test_edge_track import REACH_CFG, _hold_left, _read
from app.control.pd_image import PDImageConfig, PDImageController
from app.vision.edge_track import HOLD, PASS, STOP, EdgeTrackConfig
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


@pytest.mark.parametrize("flip", [False, True])
def test_flat_step_that_turns_back_is_not_the_next_dash(flip):
    """White board 225643 f834: the dashes run off to the left, a pen smear lies right of the last one."""
    nodes = ((325, 500, -55, 0.15), (295, 400, -60, 0.15), (290, 520, 80, 0.10))
    nodes = _mirror(nodes) if flip else nodes
    idx, n = [0, 1], len(nodes)
    det = _det(dash_turn=True)
    det.detect(paper_frame(BASE)[0])
    y, x, X, Z = np.array([nd[:4] for nd in _nodes(*nodes)(det, (2.0, 179.3))]).T
    dX, dZ = X[None, :] - X[:, None], Z[None, :] - Z[:, None]
    flat = np.zeros((n, n), bool)
    flat[1, 2] = True
    assert det._flat_tail(1, flat, y, x, np.hypot(dX, dZ))[2] == (-1.0 if flip else 1.0)     # before: the other side
    cut = det._no_turn_back(idx, flat, dX, dZ)
    assert det._flat_tail(1, cut, y, x, np.hypot(dX, dZ)) is None
    assert flat[1, 2] and det._no_turn_back([1], flat, dX, dZ)[1, 2]                         # one dash: no direction yet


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


# ---- off_lat: the car stands on the floor beside the board and reads the real lane on it (white board 225805 f580-640) ----
OFF_CFG = replace(REACH_CFG, reach_ef=0.0, off_lat=1.5)


def test_off_lat_keeps_the_hold_running_out_to_a_stop():
    det, tr, w_far = _hold_left(OFF_CFG)
    t0 = tr.t_seen
    for k in range(80):
        _read(det, tr, t0 + 0.1 + 0.04 * k, -1.65, -1.9, w_far)
        assert tr.mode in (HOLD, STOP)
    assert tr.mode == STOP and tr.t_seen == t0
    for k in range(3):                                         # put back on the lane: it goes on
        _read(det, tr, t0 + 4.0 + 0.04 * k, -0.4, -0.3, w_far)
    assert tr.mode == PASS


def test_off_lat_off_by_default_and_not_in_pass():
    assert EdgeTrackConfig().off_lat == 0.0
    det, tr, w_far = _hold_left(replace(OFF_CFG, off_lat=0.0))
    for k in range(3):
        _read(det, tr, tr.t_seen + 0.1 + 0.04 * k, -1.65, -1.9, w_far)
    assert tr.mode == PASS                                     # before: trusted, the hold started over
    det, tr, w_far = _hold_left(OFF_CFG)
    for k, lat in enumerate((-0.4, -0.4, -0.4, -1.9)):
        _read(det, tr, tr.t_seen + 0.1 + 0.04 * k, -1.65, lat, w_far)
    assert tr.mode == PASS                                     # on the lane already: followed as before


def test_candidate_is_s14y7_plus_the_new_keys():
    y7, y9 = (_CFG.format(n) for n in ("s14y7", "s14y9"))
    d7, d9 = DetectorConfig.overrides(y7), DetectorConfig.overrides(y9)
    assert {k for k in d9 if d9[k] != d7.get(k)} == {"dash_turn", "dash_elbow", "far_sat"}
    assert EdgeTrackConfig.from_yaml(y9) == replace(EdgeTrackConfig.from_yaml(y7), off_lat=1.5)
    assert PDImageConfig.from_yaml(y9) == replace(PDImageConfig.from_yaml(y7), wide_entry=1.0, we_r_out_m=1.0,
                                                  we_max_off_m=0.02, we_inside=-1.0)


@pytest.mark.parametrize("side", [1.0, -1.0])
def test_wide_entry_target_stays_outside_through_the_bend(side):
    c = PDImageController.for_detector(BASE, PDImageConfig.from_yaml(_CFG.format("s14y9")))
    for k in (2.0, 5.0, 12.0):                                  # 1/m: gentle, tight, tighter than the car can turn
        c.near_curvature = lambda s, k=k: (side * k, 0.059)
        for i in range(20):
            o, _ = c.wide_entry_offset(None, 100.0 * k + 0.04 * i)
        assert o == pytest.approx(-side * 0.02)                 # right bend (+) -> target 2 cm to the left
