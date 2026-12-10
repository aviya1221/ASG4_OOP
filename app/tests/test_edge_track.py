"""S14p tracked-edge fallback (app/vision/edge_track.py) on synthetic line components.

The line mask is drawn from ground coordinates with the tracker's own camera, so the expected
target (the edge moved half a lane width toward the car) is known exactly."""
import cv2
import numpy as np
import pytest
from dataclasses import replace

from app.control.pd_image import PDImageController
from app.vision.edge_track import GRACE, HOLD, PASS, STOP, TRACK, EdgeTrackConfig, EdgeTracker
from app.vision.lane_detector import Detection, DetectorConfig, LaneDetector
from app.vision.lane_state import LaneState

DC = DetectorConfig.from_yaml()
WIDTH = DC.k_width * (DC.near_row - DC.vp_y)        # lane width at near_row (px), nominal pitch
ON = EdgeTrackConfig(enabled=True)


def make():
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    return det, EdgeTracker(det, ON)


def cam(tr):
    return tr._cam(WIDTH)


def roi(det):
    return int(det.band_idx.min()), int(det.band_idx.max()) + 1


def set_lines(det, tr, lines):
    """Draw ground polylines [(X array, Z array), ...] into the scan region and label them like
    `_mark_solid_cc` does (connected components of the line mask)."""
    y0, y1 = roi(det)
    mask = np.zeros((y1 - y0, DC.proc_w), np.uint8)
    for X, Z in lines:
        x, y = cam(tr).to_image(np.asarray(X, float), np.asarray(Z, float))
        pts = np.column_stack([x, y - y0]).round().astype(np.int32)
        cv2.polylines(mask, [pts], False, 255, 3)
    _, lab, stats, cents = cv2.connectedComponentsWithStats(mask, connectivity=8)
    det._cc = (lab, stats, cents, y0, np.zeros(len(stats), bool))


def edge_pts(det, tr, X, Z):
    """The edge's points on the detector's scan rows (what the DP path matches)."""
    x, y = cam(tr).to_image(np.asarray(X, float), np.asarray(Z, float))
    o = np.argsort(y)
    ys = det.rows.astype(float)
    xs = np.interp(ys, y[o], x[o])
    ok = (ys >= y.min()) & (ys <= y.max())
    return np.column_stack([ys[ok], xs[ok]])


def state(conf=0.8, tier=0, x_near=None, x_far=None, visible=(True, True, True)):
    x_near = DC.cam_x if x_near is None else x_near
    x_far = DC.cam_x + 0.2 * WIDTH if x_far is None else x_far
    poly = np.polyfit([DC.far_row, DC.near_row], [x_far, x_near], 1)
    return LaneState(t=0.0, center_poly=np.concatenate([[0.0], poly]), left_poly=None, right_poly=None,
                     lane_width=WIDTH, lateral_err=(x_near - DC.cam_x) / WIDTH, heading_err=0.0, curvature_ahead=np.zeros(3),
                     visible=visible, fallback_tier=tier, confidence=conf)


def detection(det, right=None, left=None, st=None):
    e = np.empty((0, 2))
    return Detection(rows=det.rows, runs=[], line_pts=(e if left is None else left, e, e if right is None else right),
                     width_model=(DC.k_width, DC.vp_y), state=st)


Z = np.linspace(0.6, 4.0, 60)
RIGHT_EDGE = (np.full_like(Z, 1.0), Z)                  # straight road, right edge 1 lane right of the car


def trusted_frame(det, tr, t=0.0):
    set_lines(det, tr, [RIGHT_EDGE])
    s = state()
    return tr.step(detection(det, right=edge_pts(det, tr, *RIGHT_EDGE), st=s), s, t, WIDTH), s


def lost_frame(det, tr, t, lines=(RIGHT_EDGE,), filt=None):
    set_lines(det, tr, list(lines))
    filt = filt if filt is not None else state(conf=0.2, tier=3, visible=(False, False, False))
    return tr.step(detection(det, st=None), filt, t, WIDTH)


def test_off_by_default_passes_through():
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr = EdgeTracker(det)
    s = state(conf=0.1, tier=3)
    assert tr.step(detection(det), s, 0.0, WIDTH) is s and tr.mode == PASS


def test_trusted_frame_passes_and_remembers_the_edge():
    det, tr = make()
    out, s = trusted_frame(det, tr)
    assert out is s and tr.mode == PASS
    assert tr.edge is not None and tr.fwd is not None and tr.fwd[1] > 0.9   # along the road, away from the car
    assert tr.turn == 1.0                                                   # trusted centre goes right


def test_untrusted_frame_follows_the_edge_half_a_lane_toward_the_car():
    det, tr = make()
    trusted_frame(det, tr)
    out = lost_frame(det, tr, 0.05)
    assert tr.mode == TRACK and out.confidence == ON.track_conf and out.fallback_tier == 1
    for y in (DC.near_row, DC.far_row):
        zr = float(cam(tr).z_of_row(np.array([y]))[0])
        x_exp = float(cam(tr).to_image(np.array([0.5]), np.array([zr]))[0][0])
        w_y = WIDTH * (y - DC.vp_y) / (DC.near_row - DC.vp_y)
        assert abs(out.center_x(y) - x_exp) < 0.1 * w_y


def test_lone_line_side_is_not_reassigned_while_tracking():
    """S13s fault (3): the filter accepts the tracked RIGHT edge as a LEFT edge (road on its
    right, so the centre one lane to its right); the tracker keeps the road on the car's side."""
    det, tr = make()
    trusted_frame(det, tr)
    wrong = state(conf=0.3, tier=1, x_near=DC.cam_x + 2.0 * WIDTH, x_far=DC.cam_x + 2.0 * WIDTH,
                  visible=(True, False, False))
    set_lines(det, tr, [RIGHT_EDGE])
    det_wrong = detection(det, left=edge_pts(det, tr, *RIGHT_EDGE), st=wrong)
    out = tr.step(det_wrong, wrong, 0.05, WIDTH)
    assert tr.mode == TRACK
    z_near = cam(tr).z_of_row(np.array([DC.near_row]))
    edge_x = float(cam(tr).to_image(np.array([1.0]), z_near)[0][0])
    assert out.center_x(DC.near_row) < edge_x                 # target left of the right edge, on the road


def test_hairpin_follows_the_edge_ahead_not_its_far_side():
    """A right U whose inner edge runs across the image: the target goes right (the way the car
    drove along the edge), never toward the edge's folded-back far side."""
    det, tr = make()
    trusted_frame(det, tr)
    th = np.linspace(np.pi, 0.0, 80)                         # inner edge: half circle around (1.6, 1.4)
    u_edge = (1.6 + 0.6 * np.cos(th), 1.4 + 0.6 * np.sin(th))
    # bridge from the straight edge into the U so the component stays one line
    bridge = (np.full(20, 1.0), np.linspace(0.6, 1.4, 20))
    tr.edge = edge_pts(det, tr, *bridge)
    set_lines(det, tr, [bridge, u_edge])
    out = tr.step(detection(det), state(conf=0.2, tier=3), 0.05, WIDTH)
    assert tr.mode == TRACK
    assert out.center_x(DC.far_row) > DC.cam_x                # steers right, around the U


def test_edge_lost_holds_the_turn_then_stops():
    det, tr = make()
    trusted_frame(det, tr)
    out = lost_frame(det, tr, 0.05, lines=())
    assert tr.mode == HOLD and out.fallback_tier == 3 and out.confidence == ON.hold_conf
    assert out.center_x(DC.near_row) - DC.cam_x == pytest.approx(ON.hold_e * WIDTH)
    assert tr.edge is None                                    # never picked up again from scratch
    lost_frame(det, tr, 0.05 + ON.hold_s / 2, lines=(RIGHT_EDGE,))
    assert tr.mode == HOLD                                    # the line is back, but not re-acquired
    out = lost_frame(det, tr, 0.1 + ON.hold_s, lines=())
    assert tr.mode == STOP and out.confidence == 0.0


def test_tracking_is_limited_since_the_last_trusted_frame():
    det, tr = make()
    trusted_frame(det, tr)
    for t in np.arange(0.05, ON.track_s, 0.25):               # found on every frame
        lost_frame(det, tr, float(t))
        assert tr.mode == TRACK
    lost_frame(det, tr, ON.track_s + 0.01)                    # still found, but too long without trust
    assert tr.mode == HOLD


def test_one_trusted_frame_does_not_end_a_fallback():
    """192342 f915: a single bad tier-0 frame at the apex flipped the held turn."""
    det, tr = make()
    trusted_frame(det, tr)
    lost_frame(det, tr, 0.05, lines=())
    assert tr.mode == HOLD
    turn = tr.turn
    for k in range(ON.trust_frames - 1):
        bad = state(x_far=DC.cam_x - 1.0 * WIDTH)             # trusted-looking, centre to the left
        set_lines(det, tr, [])
        tr.step(detection(det, st=bad), bad, 0.1 + 0.03 * k, WIDTH)
        assert tr.mode == HOLD and tr.turn == turn
    trusted_frame(det, tr, 0.1 + 0.03 * ON.trust_frames)
    assert tr.mode == PASS


def test_switch_is_flagged_and_pd_derivative_resets():
    det, tr = make()
    trusted_frame(det, tr)
    assert not tr.switched
    lost_frame(det, tr, 0.05)
    assert tr.switched
    lost_frame(det, tr, 0.1)
    assert not tr.switched
    pd = PDImageController.for_detector(DC)
    pd.step(state(x_near=DC.cam_x - WIDTH), 0.0)
    pd.step(state(x_near=DC.cam_x), 0.03)
    assert pd._de != 0.0
    pd.reset_derivative()
    assert pd._de == 0.0 and pd._prev_e is None


def test_light_on_dark_is_never_touched():
    det, tr = make()
    det._last_polarity = "light_on_dark"
    s = state(conf=0.1, tier=3)
    assert tr.step(detection(det), s, 0.0, WIDTH) is s and tr.mode == PASS


def test_from_yaml(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("pd:\n  kp: 0.2\nedge_track:\n  enabled: true\n  hold_s: 1.0\n  trust_frames: 4\n", encoding="utf-8")
    c = EdgeTrackConfig.from_yaml(p)
    assert c.enabled is True and c.hold_s == 1.0 and c.trust_frames == 4 and isinstance(c.trust_frames, int)
    p.write_text("pd:\n  kp: 0.2\n", encoding="utf-8")
    assert EdgeTrackConfig.from_yaml(p).enabled is False
    p.write_text("edge_track:\n  bogus: 1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        EdgeTrackConfig.from_yaml(p)


def test_pipeline_default_is_unchanged():
    from app.pipeline import Pipeline
    pipe = Pipeline()
    assert pipe.edge_track.cfg.enabled is False


# ---- S14q: target continuity + inner-edge preference (drive 224945, top-right corner) ----
LEFT_EDGE = (np.full_like(Z, -1.0), Z)                  # left edge 1 lane left of the car


def test_keep_offset_targets_the_trusted_centre_not_the_outer_lane():
    """The tracker followed the OUTER (left) edge of a right-hand lane: offset 0.5 aimed half a lane off
    it; keep_offset aims at the trusted centre's distance (here 1 lane: the centre is under the car)."""
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr = EdgeTracker(det, EdgeTrackConfig(enabled=True, keep_offset=True))
    set_lines(det, tr, [LEFT_EDGE])
    s = state(x_far=DC.cam_x)                                   # straight, centre under the car
    tr.step(detection(det, left=edge_pts(det, tr, *LEFT_EDGE), st=s), s, 0.0, WIDTH)
    assert tr.offset == pytest.approx(1.0, abs=0.1)
    out = lost_frame(det, tr, 0.05, lines=(LEFT_EDGE,))
    assert tr.mode == TRACK
    w_near = WIDTH
    assert abs(out.center_x(DC.near_row) - DC.cam_x) < 0.15 * w_near


def test_keep_offset_off_keeps_the_old_half_lane():
    det, tr = make()
    trusted_frame(det, tr)
    assert tr.offset == ON.offset


def test_prefer_inner_remembers_the_inside_edge_of_the_turn():
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    both = (LEFT_EDGE, RIGHT_EDGE)
    for prefer, side in ((False, -1.0), (True, 1.0)):
        tr = EdgeTracker(det, EdgeTrackConfig(enabled=True, prefer_inner=prefer))
        set_lines(det, tr, list(both))
        s = state(x_far=DC.cam_x + 0.3 * WIDTH)                  # turns right: the right edge is inside
        left = edge_pts(det, tr, *LEFT_EDGE)
        right = edge_pts(det, tr, *RIGHT_EDGE)[:-2]             # fewer points than the left (outer) edge
        tr.step(detection(det, left=left, right=right, st=s), s, 0.0, WIDTH)
        X, _ = cam(tr).to_ground(tr.edge[:, 1], tr.edge[:, 0])
        assert np.sign(np.median(X)) == side


def _relock_flip_then_drop(cfg):
    """S14t (drive 225805 f512-515): hold LEFT, 3 trusted frames (the count runs during the hold), the
    third re-locks with the centre to the RIGHT (far leg), the next frame drops out."""
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr = EdgeTracker(det, cfg)
    left = state(x_far=DC.cam_x - 0.5 * WIDTH)
    set_lines(det, tr, [])
    tr.step(detection(det, st=left), left, 0.0, WIDTH)
    assert tr.turn == -1.0
    lost_frame(det, tr, 0.04, lines=())
    assert tr.mode == HOLD
    right = state(x_far=DC.cam_x + 1.0 * WIDTH)
    for k in range(cfg.trust_frames):
        tr.step(detection(det, st=right), right, 0.08 + 0.04 * k, WIDTH)
    assert tr.mode == PASS                                     # a legitimate re-lock
    out = lost_frame(det, tr, 0.08 + 0.04 * cfg.trust_frames, lines=())
    return tr, out


def test_relock_flip_then_dropout_holds_the_old_side_with_turn_confirm():
    tr, out = _relock_flip_then_drop(EdgeTrackConfig(enabled=True, track_s=0.0, turn_confirm=3))
    assert tr.mode == HOLD and tr.turn == -1.0
    assert out.center_x(DC.near_row) < DC.cam_x                # holds left, never full right
    tr, out = _relock_flip_then_drop(EdgeTrackConfig(enabled=True, track_s=0.0))   # pre-S14t: flips
    assert tr.turn == 1.0 and out.center_x(DC.near_row) > DC.cam_x


def test_turn_confirm_takes_a_side_change_that_persists():
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr = EdgeTracker(det, EdgeTrackConfig(enabled=True, track_s=0.0, turn_confirm=3))
    set_lines(det, tr, [])
    left, right = state(x_far=DC.cam_x - 0.5 * WIDTH), state(x_far=DC.cam_x + 0.5 * WIDTH)
    tr.step(detection(det, st=left), left, 0.0, WIDTH)
    for k, want in enumerate((-1.0, -1.0, 1.0)):              # the S: right on 3 trusted frames in a row
        tr.step(detection(det, st=right), right, 0.04 * (k + 1), WIDTH)
        assert tr.turn == want


def test_pipeline_writes_edge_debug_only_when_on():
    from app.pipeline import EDGE_DEBUG, Pipeline, debug_row
    frame = np.full((DC.proc_h, DC.proc_w, 3), 200, np.uint8)
    off = Pipeline()
    assert off.debug_fields() == () and not set(EDGE_DEBUG) & set(debug_row(off.step(frame, 0.0)))
    on = Pipeline(edge_cfg=ON)
    assert on.debug_fields() == EDGE_DEBUG and set(EDGE_DEBUG) <= set(debug_row(on.step(frame, 0.0)))


# ---- S14x: hold grace (block 164301 lap 3: a full-lock hold on the straight just before the bend) ----
GRACE_CFG = EdgeTrackConfig(enabled=True, track_s=0.0, turn_confirm=3, hold_grace=3, grace_ef_max=0.5)


def _grace_tracker(cfg, ef_lw):
    """Trusted bend to the LEFT (turn -1), then trusted frames with the centre at e_far = ef_lw lane widths."""
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr = EdgeTracker(det, cfg)
    set_lines(det, tr, [])
    w_far = WIDTH * tr._far_scale()
    bend = state(x_far=DC.cam_x - 1.3 * w_far)
    tr.step(detection(det, st=bend), bend, 0.0, WIDTH)
    assert tr.turn == -1.0
    s = state(x_far=DC.cam_x + ef_lw * w_far)
    tr.step(detection(det, st=s), s, 0.04, WIDTH)
    return det, tr, s


def test_grace_keeps_the_last_centre_while_the_bend_has_not_started():
    det, tr, s = _grace_tracker(GRACE_CFG, -0.21)
    assert tr.last_ef == pytest.approx(-0.21, abs=1e-6)
    confs = []
    for k in range(GRACE_CFG.hold_grace):
        out = lost_frame(det, tr, 0.08 + 0.04 * k, lines=())
        assert tr.mode == GRACE and out.fallback_tier == 2
        assert out.center_x(DC.near_row) == pytest.approx(s.center_x(DC.near_row))   # no full-lock target
        assert out.center_x(DC.far_row) == pytest.approx(s.center_x(DC.far_row))
        confs.append(out.confidence)
    assert confs[0] == GRACE_CFG.grace_conf and confs == sorted(confs, reverse=True)
    assert max(confs) < GRACE_CFG.conf_trust
    out = lost_frame(det, tr, 0.2, lines=())                    # past the grace: today's hold
    assert tr.mode == HOLD and out.center_x(DC.near_row) < DC.cam_x


def test_one_trusted_frame_ends_the_grace():
    det, tr, s = _grace_tracker(GRACE_CFG, -0.21)
    lost_frame(det, tr, 0.08, lines=())
    assert tr.mode == GRACE
    tr.step(detection(det, st=s), s, 0.12, WIDTH)
    assert tr.mode == PASS                                     # no trust_frames needed after a grace
    lost_frame(det, tr, 0.16, lines=())
    assert tr.mode == GRACE                                    # a new dropout gets a new grace


def test_inside_the_bend_the_hold_starts_at_once():
    det, tr, _ = _grace_tracker(GRACE_CFG, -1.3)
    out = lost_frame(det, tr, 0.08, lines=())
    assert tr.mode == HOLD and out.fallback_tier == 3
    assert out.center_x(DC.near_row) - DC.cam_x == pytest.approx(-GRACE_CFG.hold_e * WIDTH)


def test_grace_off_by_default():
    det, tr, _ = _grace_tracker(EdgeTrackConfig(enabled=True, track_s=0.0, turn_confirm=3), -0.21)
    lost_frame(det, tr, 0.08, lines=())
    assert tr.mode == HOLD


# ---- S14o2: side votes (block 233935: the hold kept full LEFT at the right bend after the S-middle U) ----
FLIP_CFG = EdgeTrackConfig(enabled=True, track_s=0.0, turn_confirm=3, flip_votes=2, flip_ef=1.0)


def _flip_tracker(cfg):
    """Trusted bend to the LEFT (turn -1), then the lane lost (hold left)."""
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr = EdgeTracker(det, cfg)
    set_lines(det, tr, [])
    w_far = WIDTH * tr._far_scale()
    bend = state(x_far=DC.cam_x - 1.8 * w_far)
    tr.step(detection(det, st=bend), bend, 0.0, WIDTH)
    assert tr.turn == -1.0
    return det, tr, w_far


def _accepted(det, tr, t, ef_lw, w_far, conf=0.45):
    """A frame the filter accepted (tier 0) but below conf_trust: not trusted, a vote only."""
    s = state(conf=conf, x_far=DC.cam_x + ef_lw * w_far)
    return tr.step(detection(det, st=s), s, t, WIDTH)


def test_votes_flip_the_hold_side_through_alternating_rejections():
    det, tr, w_far = _flip_tracker(FLIP_CFG)
    lost_frame(det, tr, 0.04, lines=())
    assert tr.mode == HOLD and tr.turn == -1.0
    _accepted(det, tr, 0.08, -0.5, w_far)                       # the U ending (|e_far| < flip_ef)
    lost_frame(det, tr, 0.12, lines=())
    _accepted(det, tr, 0.16, +1.7, w_far)                       # vote 1 for the right
    assert tr.turn == -1.0
    lost_frame(det, tr, 0.20, lines=())
    _accepted(det, tr, 0.24, +2.5, w_far)                       # vote 2: flip, mid-hold
    assert tr.flipped and tr.turn == 1.0
    out = lost_frame(det, tr, 0.28, lines=())
    assert tr.mode == HOLD and out.center_x(DC.near_row) > DC.cam_x   # holds right now


def test_votes_off_by_default_keep_the_old_side():
    det, tr, w_far = _flip_tracker(EdgeTrackConfig(enabled=True, track_s=0.0, turn_confirm=3))
    for k, ef in enumerate((-0.5, +1.7, +2.5, +2.5)):
        lost_frame(det, tr, 0.04 + 0.08 * k, lines=())
        _accepted(det, tr, 0.08 + 0.08 * k, ef, w_far)
    assert tr.turn == -1.0


def test_a_jump_without_the_bend_ending_does_not_vote():
    """152920 f931-935: accepted right reads straight after the left bend's -2.2 (facing the board's edge)."""
    det, tr, w_far = _flip_tracker(FLIP_CFG)
    lost_frame(det, tr, 0.04, lines=())
    for k in range(4):
        _accepted(det, tr, 0.08 + 0.04 * k, +2.2, w_far)
    assert tr.turn == -1.0


def test_votes_expire_and_a_same_side_read_clears_them():
    det, tr, w_far = _flip_tracker(FLIP_CFG)
    lost_frame(det, tr, 0.04, lines=())
    _accepted(det, tr, 0.08, -0.5, w_far)
    _accepted(det, tr, 0.12, +1.7, w_far)
    _accepted(det, tr, 0.12 + FLIP_CFG.flip_window_s + 0.04, +1.7, w_far)   # the first vote expired
    assert tr.turn == -1.0
    _accepted(det, tr, 0.9, -1.8, w_far)                        # strong read for the old side: start over
    _accepted(det, tr, 0.94, +1.7, w_far)                       # no mid read since: no vote
    assert tr.turn == -1.0


def test_no_votes_while_stopped():
    det, tr, w_far = _flip_tracker(FLIP_CFG)
    t = 0.04
    while tr.mode != STOP:
        lost_frame(det, tr, t, lines=())
        t += 0.1
    for k, ef in enumerate((-0.5, +1.7, +2.5)):
        _accepted(det, tr, t + 0.04 * k, ef, w_far, conf=0.35)
    assert tr.turn == -1.0


# ---- S14g: reach guard (board #2, 174552: lanes fitted onto the floor beside a board corner) ----
REACH_CFG = EdgeTrackConfig(enabled=True, track_s=0.0, turn_confirm=3, flip_votes=2, flip_ef=1.0,
                            hold_grace=3, grace_ef_max=0.8, reach_ef=1.4, reach_lat=0.5)


def _read(det, tr, t, ef_lw, lat_lw, w_far, conf=0.8):
    """A filter-accepted frame (trusted at conf 0.8) with its centre at e_far / lat lane widths."""
    s = state(conf=conf, x_near=DC.cam_x + lat_lw * WIDTH, x_far=DC.cam_x + ef_lw * w_far)
    return tr.step(detection(det, st=s), s, t, WIDTH)


def _hold_left(cfg):
    det, tr, w_far = _flip_tracker(cfg)
    lost_frame(det, tr, 0.04, lines=())
    assert tr.mode == HOLD and tr.turn == -1.0
    return det, tr, w_far


def test_reach_floor_side_relock_keeps_the_hold():
    """Bend X f536-538: 3 trusted frames of a lane out on the floor side (e_far +2.3, lat +1.0) during a left hold."""
    det, tr, w_far = _hold_left(REACH_CFG)
    for k in range(5):
        out = _read(det, tr, 0.08 + 0.04 * k, +2.3, +1.0, w_far)
        assert tr.out_of_reach and tr.mode == HOLD and tr.turn == -1.0
        assert out.center_x(DC.near_row) < DC.cam_x                 # still full left
    det, tr, w_far = _hold_left(replace(REACH_CFG, reach_ef=0.0))   # off: the old re-lock
    for k in range(3):
        _read(det, tr, 0.08 + 0.04 * k, +2.3, +1.0, w_far)
    assert tr.mode == PASS


def test_reach_keeps_real_relocks():
    """A real bend in view has the near centre close or on the other side (174552 f511, 233935 f1112);
    a read on the hold's own side is never dropped."""
    for ef, lat in ((+2.3, -0.3), (+2.3, +0.3), (+1.2, +1.0), (-2.3, -1.0)):
        det, tr, w_far = _hold_left(REACH_CFG)
        for k in range(3):
            _read(det, tr, 0.08 + 0.04 * k, ef, lat, w_far)
        assert not tr.out_of_reach and tr.mode == PASS, (ef, lat)


def test_reach_floor_side_reads_do_not_vote():
    """Bend Y f1461-1462: accepted reads far right with the near centre right too voted the hold over."""
    det, tr, w_far = _hold_left(REACH_CFG)
    _read(det, tr, 0.08, -0.5, 0.0, w_far, conf=0.45)                # the U ending
    _read(det, tr, 0.12, +1.7, +0.6, w_far, conf=0.45)
    _read(det, tr, 0.16, +2.5, +0.7, w_far, conf=0.45)
    assert tr.turn == -1.0 and not tr.flipped
    det, tr, w_far = _hold_left(REACH_CFG)                         # 233935 shape: near centre on the other side
    _read(det, tr, 0.08, -0.5, 0.0, w_far, conf=0.45)
    _read(det, tr, 0.12, +1.7, -1.2, w_far, conf=0.45)
    _read(det, tr, 0.16, +3.8, -0.75, w_far, conf=0.45)
    assert tr.flipped and tr.turn == 1.0


def test_reach_floor_side_read_does_not_end_the_grace():
    det, tr, _ = _grace_tracker(REACH_CFG, -0.21)
    lost_frame(det, tr, 0.08, lines=())
    assert tr.mode == GRACE
    _read(det, tr, 0.12, +1.73, +0.6, WIDTH * tr._far_scale())
    assert tr.mode == GRACE and tr.turn == -1.0


def test_reach_off_by_default_and_config_loads():
    assert EdgeTrackConfig().reach_ef == 0.0
    c = EdgeTrackConfig.from_yaml("app/control/config/tuned_real_comp_crawl_s14g.yaml")
    assert (c.reach_ef, c.reach_lat) == (1.4, 0.5)


# ---- S14g4: hold reach (235216 bend Y3 f1561-1563: floor tile seams past the board edge voted a left hold right) ----
HREACH_CFG = replace(REACH_CFG, hold_reach_ef=0.8, hold_reach_lat=0.15)
Y3 = ((+0.97, +0.20), (+1.05, +0.28), (+1.11, +0.34), (+0.95, +0.37))


def test_hold_reach_seam_reads_neither_end_nor_flip_the_hold():
    det, tr, w_far = _hold_left(HREACH_CFG)
    for k, (ef, lat) in enumerate(Y3):
        out = _read(det, tr, 0.08 + 0.04 * k, ef, lat, w_far, conf=0.6 + 0.05 * k)
        assert tr.out_of_reach and tr.mode == HOLD and tr.turn == -1.0 and not tr.flipped
        assert out.center_x(DC.near_row) < DC.cam_x
    det, tr, w_far = _hold_left(REACH_CFG)                          # S14g thresholds only: the live flip
    for k, (ef, lat) in enumerate(Y3):
        _read(det, tr, 0.08 + 0.04 * k, ef, lat, w_far, conf=0.6 + 0.05 * k)
    assert tr.turn == 1.0


def test_hold_reach_keeps_real_reversals_and_applies_only_while_holding():
    det, tr, w_far = _hold_left(HREACH_CFG)                         # 233935 shape: near centre on the hold side
    _read(det, tr, 0.08, -0.5, 0.0, w_far, conf=0.45)
    _read(det, tr, 0.12, +1.7, -1.2, w_far, conf=0.45)
    _read(det, tr, 0.16, +3.8, -0.75, w_far, conf=0.45)
    assert tr.flipped and tr.turn == 1.0
    det, tr, _ = _grace_tracker(HREACH_CFG, -0.21)                 # in grace the S14g thresholds stay
    lost_frame(det, tr, 0.08, lines=())
    assert tr.mode == GRACE
    _read(det, tr, 0.12, +1.0, +0.3, WIDTH * tr._far_scale())
    assert not tr.out_of_reach and tr.mode == PASS


def test_hold_reach_waits_for_the_hold_age():
    """093559 f798-801: a hold 2 frames old on a stale side must still end on the real bend read."""
    det, tr, w_far = _hold_left(replace(HREACH_CFG, hold_reach_s=0.4))
    for k, (ef, lat) in enumerate(Y3[:3]):
        _read(det, tr, 0.08 + 0.04 * k, ef, lat, w_far, conf=0.6 + 0.05 * k)
    assert not tr.out_of_reach and tr.turn == 1.0                  # 0.04-0.12 s into the hold: as S14g
    det, tr, w_far = _hold_left(replace(HREACH_CFG, hold_reach_s=0.4))
    for k in range(12):                                            # the hold goes on for 0.48 s
        lost_frame(det, tr, 0.08 + 0.04 * k, lines=())
    assert tr.mode == HOLD
    for k, (ef, lat) in enumerate(Y3):
        _read(det, tr, 0.6 + 0.04 * k, ef, lat, w_far, conf=0.6 + 0.05 * k)
        assert tr.out_of_reach and tr.mode == HOLD and tr.turn == -1.0


def test_hold_reach_off_by_default_and_config_loads():
    assert EdgeTrackConfig().hold_reach_ef == 0.0
    c = EdgeTrackConfig.from_yaml("app/control/config/tuned_real_comp_crawl_s14g4.yaml")
    assert c.hold_reach_ef > 0 and c.hold_reach_lat > 0
    assert EdgeTrackConfig.from_yaml("app/control/config/tuned_real_comp_crawl_s14g3.yaml").hold_reach_ef == 0.0


# ---- S14g2: grace side (212528 f3250-3251: the grace kept a straight / right centre at the left bend X) ----
SIDE_CFG = replace(GRACE_CFG, grace_side=True)


def test_grace_side_steers_straight_when_the_last_centre_is_opposite_the_turn():
    det, tr, s = _grace_tracker(SIDE_CFG, +0.13)                 # turn = left, last far centre slightly right
    assert tr.turn == -1.0 and tr.last_ef > 0
    out = lost_frame(det, tr, 0.08, lines=())
    assert tr.mode == GRACE and out.fallback_tier == 2
    assert out.center_x(DC.near_row) == pytest.approx(DC.cam_x)  # straight: neither the wrong side nor full lock
    assert out.center_x(DC.far_row) == pytest.approx(DC.cam_x)
    assert out.confidence == SIDE_CFG.grace_conf


def test_grace_side_keeps_a_centre_on_the_turn_side():
    det, tr, s = _grace_tracker(SIDE_CFG, -0.21)
    out = lost_frame(det, tr, 0.08, lines=())
    assert tr.mode == GRACE and out.center_x(DC.far_row) == pytest.approx(s.center_x(DC.far_row))


def test_grace_side_off_by_default_and_config_loads():
    det, tr, s = _grace_tracker(GRACE_CFG, +0.13)
    out = lost_frame(det, tr, 0.08, lines=())
    assert out.center_x(DC.far_row) == pytest.approx(s.center_x(DC.far_row))   # S14x: keeps the right centre
    assert EdgeTrackConfig().grace_side is False
    assert EdgeTrackConfig.from_yaml("app/control/config/tuned_real_comp_crawl_s14g2.yaml").grace_side is True
    assert EdgeTrackConfig.from_yaml("app/control/config/tuned_real_comp_crawl_s14g.yaml").grace_side is False


# ---- S14g6: side kept after a stop (113432 bend Y pass 2: restart on a lane built on "#2" strokes flipped a left hold right) ----
KEEP_CFG = replace(FLIP_CFG, keep_side_after_stop=True)


def _stopped_left(cfg):
    """Left bend (turn -1), the lane lost: hold left until the hold runs out -> STOP."""
    det, tr, w_far = _flip_tracker(cfg)
    t = 0.04
    while tr.mode != STOP:
        lost_frame(det, tr, t, lines=())
        t += 0.1
    return det, tr, w_far, t


def test_keep_side_after_stop_trusted_frames_do_not_flip():
    """113432 f1451-1455: 3+ trusted frames with lat +1.41 / e_far +1.18 after the stop, then a dropout."""
    det, tr, w_far, t = _stopped_left(KEEP_CFG)
    assert tr.kept_side == -1.0
    for k in range(5):
        _read(det, tr, t + 0.04 * k, +1.18, +1.41, w_far)
    assert tr.mode == PASS and tr.turn == -1.0
    out = lost_frame(det, tr, t + 0.2, lines=())
    assert tr.mode == HOLD and out.center_x(DC.near_row) < DC.cam_x    # holds LEFT, not full right
    det, tr, w_far, t = _stopped_left(FLIP_CFG)                         # key off: the live flip
    for k in range(5):
        _read(det, tr, t + 0.04 * k, +1.18, +1.41, w_far)
    assert tr.turn == 1.0


def test_keep_side_after_stop_a_vote_still_flips():
    det, tr, w_far, t = _stopped_left(KEEP_CFG)
    for k in range(4):                                                  # re-lock on a straight (no votes while
        _read(det, tr, t + 0.04 * k, +0.3, 0.0, w_far)                  #   still in STOP: the 4th is the mid read)
    assert tr.turn == -1.0
    _read(det, tr, t + 0.16, +1.7, -0.2, w_far, conf=0.45)
    _read(det, tr, t + 0.20, +2.2, -0.3, w_far, conf=0.45)
    assert tr.flipped and tr.turn == 1.0 and tr.kept_side == 0.0


def test_keep_side_after_stop_ends_on_a_kept_side_read():
    det, tr, w_far, t = _stopped_left(KEEP_CFG)
    for k in range(3):
        _read(det, tr, t + 0.04 * k, -1.2, -0.2, w_far)                 # the left bend found again
    assert tr.kept_side == 0.0 and tr.turn == -1.0
    for k in range(3):                                                  # a later right bend: turn_confirm as before
        _read(det, tr, t + 0.2 + 0.04 * k, +0.5, 0.0, w_far)
    assert tr.turn == 1.0


def test_keep_side_after_stop_off_by_default_and_reset():
    assert EdgeTrackConfig().keep_side_after_stop is False
    det, tr, _, _ = _stopped_left(FLIP_CFG)
    assert tr.kept_side == 0.0
    det, tr, _, _ = _stopped_left(KEEP_CFG)
    tr.reset()
    assert tr.kept_side == 0.0
