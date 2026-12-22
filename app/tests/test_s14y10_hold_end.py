"""S14y10: a hold ends on the right lane in a U (new car, drive 111534 of 2026-12-21). Two rules, off by default:
detector hold_start_votes (the lane's own dashes, seen beyond its near edge line, may start a chain during a hold) and
edge_track hold_width_ratio (a far read with a lane much wider than usual does not end a hold). The frames show people,
so the geometry is drawn: a line beside the car and dashes one lane beyond it."""
from collections import deque
from dataclasses import replace

import numpy as np
import pytest

from app.pipeline import Pipeline
from app.tests.synthetic_road import paper_frame
from app.tests.test_edge_track import DC, REACH_CFG, WIDTH, _hold_left, detection, lost_frame, set_lines, state
from app.tests.test_s14y7_pink_elbow import _CFG
from app.vision.edge_track import HOLD, PASS, STOP, WIDTH_MIN_N, EdgeTrackConfig, EdgeTracker
from app.vision.lane_detector import DetectorConfig, LaneDetector

MODEL = (DC.k_width, DC.vp_y)
LINE_Z = np.linspace(0.45, 2.5, 60)
DASH = dict(X=1.3, Z=1.2, ang=0.0, half=0.2)         # 1.0 lane right of the line at X 0.3, parallel to it


def _det(votes=2, turn=1.0, side=1.0):
    """The lane's near edge line at X = side * 0.3 (typed solid), a hold to `turn` running."""
    det = LaneDetector(replace(DC, polarity="dark_on_light", dash_solid_guard=True, hold_start_votes=votes))
    det._last_polarity = "dark_on_light"
    set_lines(det, EdgeTracker(det, EdgeTrackConfig(enabled=True)), [(np.full_like(LINE_Z, 0.3 * side), LINE_Z)])
    det._cc[4][1:] = True
    det.hold_turn, det.stable_width = turn, WIDTH
    return det


def _frame(det, model=MODEL, side=1.0, **kw):
    """One frame with one dash: may it start a chain? `model`: this frame's own width model."""
    d = {**DASH, **kw}
    x, y = det.cam0.with_width_model(*MODEL).to_image(np.array([side * d["X"]]), np.array([d["Z"]]))
    a = np.radians(side * d["ang"])
    det._hold_hits.append(0.0)                         # what detect() does at the start of every frame
    dash = (np.array([np.sin(a)]), np.array([np.cos(a)]), np.array([d["half"] * MODEL[0] / model[0]]))
    return bool(det._cut_solid_links(np.zeros((1, 1), bool), y, x, model, dash)[0])


def test_off_by_default_and_on_in_s14y10_only():
    assert DetectorConfig().hold_start_votes == 0 and EdgeTrackConfig().hold_width_ratio == 0.0
    y10 = _CFG.format("s14y10")
    assert DetectorConfig.overrides(y10)["hold_start_votes"] == 2
    assert EdgeTrackConfig.from_yaml(y10).hold_width_ratio == 1.33 and EdgeTrackConfig.from_yaml(y10).hold_width_lat == 0.8
    for other in ("s14y2g", "s14y7", "s14y9", "s14g8", "s14y10_hold19"):
        assert "hold_start_votes" not in DetectorConfig.overrides(_CFG.format(other))
        assert EdgeTrackConfig.from_yaml(_CFG.format(other)).hold_width_ratio == 0.0


# ---- rule 1: the dashes beyond the lane's near edge line ----
@pytest.mark.parametrize("side", [1.0, -1.0])
def test_dash_beyond_the_line_starts_a_chain_on_the_second_frame_of_a_hold(side):
    det = _det(turn=side, side=side)
    assert [_frame(det, side=side) for _ in range(3)] == [False, True, True]
    assert not any(_frame(_det(votes=0, turn=side, side=side), side=side) for _ in range(3))      # off: refused, as before
    det = _det(turn=0.0, side=side)                                                              # no hold: refused
    assert not any(_frame(det, side=side) for _ in range(3))


def test_two_of_the_last_three_frames():
    det = _det()
    assert [_frame(det, half=h) for h in (0.2, 0.02, 0.2)] == [False, False, True]       # one bad frame between is fine
    det = _det()
    assert [_frame(det, half=h) for h in (0.2, 0.02, 0.02, 0.2)] == [False] * 4          # two are not


def test_votes_of_the_other_side_do_not_count():
    det = _det()
    _frame(det)
    det.hold_turn = -1.0                                # the hold changed side: its votes start again, and the dash is on the wrong side
    assert not _frame(det)
    det.hold_turn = 1.0
    det._hold_hits = deque([-1.0, -1.0], maxlen=3)
    assert not _frame(det)


@pytest.mark.parametrize("why, turn, kw", [
    ("on the other side of the line than the turn", -1.0, {}),
    ("the next lane's dashes", 1.0, dict(X=1.9)),
    ("a mark beside the line", 1.0, dict(X=0.7)),
    ("across the lane", 1.0, dict(ang=60.0)),
    ("a speck", 1.0, dict(half=0.05)),
    ("a piece of a line", 1.0, dict(half=0.45)),
    ("too far ahead", 1.0, dict(Z=1.7)),
])
def test_other_marks_stay_refused(why, turn, kw):
    det = _det(turn=turn)
    assert not any(_frame(det, **kw) for _ in range(4)), why


def test_sizes_in_stable_lane_widths_not_this_frames():
    """In a hold the frame's own width is often wrong (111534: 296 -> 468 px): the same dash must still count."""
    for k in (0.6, 1.6):
        det = _det()
        assert [_frame(det, model=(k * MODEL[0], MODEL[1])) for _ in range(2)] == [False, True], k
    det = _det()
    det.stable_width = None                             # not known yet: no exception
    assert not any(_frame(det) for _ in range(3))


# ---- rule 2: a lane much wider than usual ----
HW = replace(REACH_CFG, reach_ef=0.0, hold_width_ratio=1.33)


def _hold(cfg):
    det, tr, w_far = _hold_left(cfg)
    tr._widths.extend([WIDTH] * WIDTH_MIN_N)
    return det, tr, w_far


def _read(det, tr, t, lat, wide, ef=0.4, conf=0.8):
    """A trusted frame whose lane is `wide` x the usual width, its near centre at `lat` lane widths of that width."""
    w = wide * WIDTH
    s = state(conf=conf, x_near=DC.cam_x + lat * w, x_far=DC.cam_x + ef * w * tr._far_scale())
    s = replace(s, lane_width=w, lateral_err=lat)
    return tr.step(detection(det, st=s), s, t, w)


def test_neighbour_lane_does_not_end_the_hold():
    """111534 f1354: a left hold, lat +1.19, width 468 instead of 296 px."""
    det, tr, _ = _hold(HW)
    for k in range(5):
        out = _read(det, tr, 0.08 + 0.04 * k, +1.19, 1.58)
        assert tr.out_of_reach and tr.mode == HOLD and tr.turn == -1.0
        assert out.center_x(DC.near_row) < DC.cam_x                 # still full left
    det, tr, _ = _hold(replace(HW, hold_width_ratio=0.0))           # off: the old re-lock on the wrong lane
    for k in range(3):
        _read(det, tr, 0.08 + 0.04 * k, +1.19, 1.58)
    assert tr.mode == PASS


def test_neighbour_lane_does_not_vote():
    for cfg, flips in ((HW, False), (replace(HW, hold_width_ratio=0.0), True)):
        det, tr, _ = _hold(cfg)
        _read(det, tr, 0.08, 0.0, 1.0, ef=-0.5, conf=0.45)           # the bend seen ending
        _read(det, tr, 0.12, +1.0, 1.58, ef=+1.7, conf=0.45)
        _read(det, tr, 0.16, +1.0, 1.58, ef=+1.7, conf=0.45)
        assert (tr.turn == 1.0) == flips


@pytest.mark.parametrize("lat, wide", [(+1.19, 1.2), (+0.7, 1.58), (-1.19, 1.58)])
def test_real_lanes_still_end_the_hold(lat, wide):
    """Usual width, or near, or on the side the car turns to: as before."""
    det, tr, _ = _hold(HW)
    for k in range(3):
        _read(det, tr, 0.08 + 0.04 * k, lat, wide)
    assert not tr.out_of_reach and tr.mode == PASS


def test_a_blocked_hold_is_no_longer_than_hold_s():
    """The hold runs out to a stop as before; the rule is for holds only, so a STOPPED car may re-lock on that lane."""
    det, tr, _ = _hold(HW)
    t0, modes = tr.t_seen, []
    for k in range(int(HW.hold_s / 0.04) + 2):
        t = 0.08 + 0.04 * k
        _read(det, tr, t, +1.19, 1.58)
        modes.append((t - t0 <= HW.hold_s, tr.mode))
    assert all(m == HOLD for inside, m in modes if inside)
    assert next(m for inside, m in modes if not inside) == STOP


# ---- the stable width both rules measure with ----
def test_stable_width_is_a_median_without_outliers():
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr = EdgeTracker(det, EdgeTrackConfig(enabled=True, track_s=0.0))
    for k in range(WIDTH_MIN_N):
        assert tr.stable_width is None
        _read(det, tr, 0.04 * k, 0.0, 1.0)
    assert tr.stable_width == pytest.approx(WIDTH)
    for k in range(40):                                 # 1.6 s on a lane read twice as wide
        _read(det, tr, 1.0 + 0.04 * k, 0.0, 2.0)
    assert tr.stable_width == pytest.approx(WIDTH)
    for k in range(60):                                 # a slow real change is followed
        _read(det, tr, 3.0 + 0.04 * k, 0.0, 1.2)
    assert tr.stable_width == pytest.approx(1.2 * WIDTH)
    lost_frame(det, tr, 6.0, lines=())
    n = len(tr._widths)
    lost_frame(det, tr, 6.04, lines=())
    assert len(tr._widths) == n                         # only trusted frames
    tr.reset()
    assert tr.stable_width is None


def test_pipeline_tells_the_detector_about_the_hold():
    p = Pipeline(replace(DC, polarity="dark_on_light"), edge_cfg=EdgeTrackConfig(enabled=True))
    seen = []
    detect = p.detector.detect
    p.detector.detect = lambda *a, **k: (seen.append((p.detector.hold_turn, p.detector.stable_width)), detect(*a, **k))[1]
    im = paper_frame(DC)[0]
    p.edge_track.turn = -1.0
    p.edge_track._widths.extend([200.0] * WIDTH_MIN_N)
    for k, mode in enumerate(("pass", "hold", "stop")):
        p.edge_track.mode = mode
        p.step(im, 0.04 * k)
    assert seen[0] == (0.0, 200.0) and seen[1][0] == -1.0 and seen[2][0] == 0.0
