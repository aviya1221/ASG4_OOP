"""S14y14 start reads: a hold about to start on a stale side takes the side of the detector's own reads since the last trusted frame.

Every case is one hold: the side before it and the detector's far centre (lane widths, `det_ef`) and tier on its grace frames and its first
frame, from debug.csv (drives of 2026-12-23) or a replay (older drives, which did not log it). None = no detection."""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml

from app.tests.test_edge_track import DC, detection
from app.tests.test_s14y7_pink_elbow import _CFG
from app.vision.edge_track import EdgeTrackConfig, EdgeTracker
from app.vision.lane_detector import DetectorConfig, LaneDetector
from app.vision.lane_state import LaneState

Y10B, START = _CFG.format("s14y10b"), _CFG.format("s14y10b_start")
OFF, ON = EdgeTrackConfig.from_yaml(Y10B), EdgeTrackConfig.from_yaml(START)
FAR_SCALE = (DC.far_row - DC.vp_y) / (DC.near_row - DC.vp_y)
W = 280.0

FIRES = {  # drive_frame: (side before, [(det e_far, tier), ...])
    "203730_f34": (-1, [(0.48, 0), (3.46, 0), (1.74, 0), (4.44, 0)]),          # C1
    "203730_f420": (-1, [(2.39, 0), (4.23, 0), (1.96, 1), (1.78, 1)]),
    "203730_f610": (-1, [(1.31, 0), (2.19, 0), (0.29, 0), (2.77, 0)]),
    "203730_f1123": (-1, [(3.79, 0), (4.54, 0), (4.07, 0), (3.66, 0)]),
    "203730_f715": (1, [(-0.24, 0), (-1.004, 0), (-1.56, 0), (-2.11, 0)]),     # S entry
    "203730_f937": (1, [(-0.70, 0), (-1.01, 0), (-1.53, 0), (-1.63, 0)]),
    "193813_f572": (-1, [(1.2, 0), (1.4, 0), (0.6, 0), (1.1, 0)]),             # U2 entry
    "193813_f1625": (-1, [(4.3, 0), (1.7, 0), (0.6, 0), (0.6, 0)]),
    "171110_f401": (-1, [(0.0, 0), (2.7, 0), (2.9, 0)]),                       # missed by stale_last_ef
    "135411_f500": (1, [(-2.5, 0), (None, 9), (None, 9), (-3.3, 0)]),
}
STAYS = {
    "135411_f450": (-1, [(None, 9), (2.0, 0), (2.2, 0), (-0.5, 0)]),           # a read on the hold's own side
    "135411_f1122": (-1, [(0.6, 0), (1.7, 0), (-0.5, 0), (1.4, 0)]),
    "130923_f1354": (1, [(-2.2, 0), (None, 9), (-2.7, 0), (None, 9)]),         # no read on the hold's first frame
    "193813_f996": (1, [(None, 9), (1.7, 0), (None, 9), (-2.4, 0)]),           # one read
    "no grace": (-1, [(4.0, 0)]),
    "weak reads": (-1, [(0.9, 0), (0.9, 0), (0.9, 0), (0.9, 0)]),
    "one edge only": (-1, [(3.0, 1), (3.0, 1), (3.0, 1), (3.0, 1)]),
}


def _state(t, ef, tier, conf, seen):
    return LaneState(t, np.array([0.0, 0.0, DC.cam_x + ef * W * FAR_SCALE]), None, None, W, 0.0, 0.0, np.zeros(3), (seen,) * 3, tier, conf)


class Drive:
    def __init__(self, cfg, side):
        det = LaneDetector(DC)
        det._last_polarity = "dark_on_light"
        self.det, self.tr, self.t = det, EdgeTracker(det, cfg), 0.0
        self.tr.turn = float(side)

    def trusted(self, ef):
        self.t += 0.04
        s = _state(self.t, ef, 0, 0.9, True)
        return self.tr.step(detection(self.det, st=s), s, self.t, W)

    def refused(self, ef, tier):
        """The filter refused this frame; the detector read `ef`."""
        self.t += 0.04
        ds = None if ef is None else _state(self.t, ef, tier, 0.9, False)
        return self.tr.step(detection(self.det, st=ds), _state(self.t, 0.0, 3, 0.1, False), self.t, W)


def hold_start(cfg, side, reads):
    d = Drive(cfg, side)
    last = side * (ON.grace_ef_max + 0.5 if len(reads) < 4 else 0.4)             # a far last centre = no grace
    if 1 < len(reads) < 4:                                                       # a shorter list: the grace began without a read
        last, reads = side * 0.4, [(None, 9)] * (4 - len(reads)) + reads
    d.trusted(last)
    for ef, tier in reads:
        assert d.tr.mode != "hold"
        out = d.refused(ef, tier)
    assert d.tr.mode == "hold"
    return d, out


@pytest.mark.parametrize("mirror", [1, -1])
@pytest.mark.parametrize("case", sorted(FIRES) + sorted(STAYS))
def test_side_of_the_hold(case, mirror):
    """Each case and its mirror image: the same rule to both sides."""
    side, reads = {**FIRES, **STAYS}[case]
    side, reads = side * mirror, [(None if ef is None else ef * mirror, tier) for ef, tier in reads]
    want = -side if case in FIRES else side
    d, out = hold_start(ON, side, reads)
    assert d.tr.start_flip == (case in FIRES) and d.tr.turn == want
    assert np.sign(out.center_x(DC.far_row) - DC.cam_x) == want                  # and it steers there on this very frame
    d0, _ = hold_start(OFF, side, reads)
    assert not d0.tr.start_flip and d0.tr.turn == side


def test_only_the_first_frame_of_a_hold():
    d, _ = hold_start(ON, -1, [(None, 9)] * 4)
    for _ in range(6):
        d.refused(3.0, 0)
        assert d.tr.mode == "hold" and d.tr.turn == -1.0 and not d.tr.start_flip


def test_reads_before_a_trusted_frame_do_not_count():
    d = Drive(ON, -1)
    d.trusted(-0.4)
    d.refused(3.0, 0), d.refused(3.0, 0)
    d.trusted(-0.4)
    for r in ((None, 9), (None, 9), (None, 9), (3.0, 0)):
        d.refused(*r)
    assert d.tr.mode == "hold" and d.tr.turn == -1.0


def test_the_flipped_hold_ends_on_the_reads_the_reach_guard_refused():
    """203730 t 80.6: the lane lies to the right at both rows; on the old side the guard refuses it, on the new side it is read."""
    s = replace(_state(1.0, 3.0, 0, 0.9, True), lateral_err=0.8)
    for cfg, refused in ((OFF, True), (ON, False)):
        d, _ = hold_start(cfg, *FIRES["203730_f1123"])
        assert d.tr._beyond_reach(s, W, d.t) == refused


def test_not_together_with_the_stale_side_rule(tmp_path):
    with pytest.raises(ValueError, match="start_reads"):
        EdgeTrackConfig(start_reads=2, stale_last_ef=0.3)
    f = tmp_path / "both.yaml"
    f.write_text("edge_track: {start_reads: 2, stale_last_ef: 0.3}\n")
    with pytest.raises(ValueError, match="start_reads"):
        EdgeTrackConfig.from_yaml(f)


def test_off_by_default_and_only_in_the_trial_profiles():
    assert EdgeTrackConfig().start_reads == 0 and OFF.start_reads == 0
    a, b = (yaml.safe_load(Path(p).read_text(encoding="utf-8")) for p in (Y10B, START))
    assert b["edge_track"].pop("start_reads") == 2 and a == b
    assert DetectorConfig.overrides(Y10B) == DetectorConfig.overrides(START)
    speed_trial = Path(_CFG.format("s14y10b_sw33")).name      # start + wait + v_max 33, checked in test_s14y14_flip_wait
    others = [p for p in Path(START).parent.glob("tuned*.yaml") if p.name not in (Path(START).name, speed_trial)]
    assert others and not any("start_reads" in p.read_text(encoding="utf-8") for p in others)
    prof = yaml.safe_load(Path("app/control/config/profiles.yaml").read_text(encoding="utf-8"))
    assert prof["default"] == "race_default" and prof["profiles"]["s14y10b_start"]["config"] == START


def test_log_column_in_this_profile_only():
    from app.pipeline import EDGE_DEBUG, START_DEBUG, Pipeline, debug_row
    from app.telemetry.recorder import TELEMETRY_HEADER
    from app.web.server import controller_cfgs
    assert TELEMETRY_HEADER == ["time", "frame", "wheel", "speed"]
    frame = np.full((DC.proc_h, DC.proc_w, 3), 200, np.uint8)
    on, off = (Pipeline(**controller_cfgs(Path(p), "pd")) for p in (START, Y10B))
    assert on.debug_fields() == EDGE_DEBUG + START_DEBUG and off.debug_fields() == EDGE_DEBUG
    assert debug_row(on.step(frame, 0.0))["et_start"] == 0 and "et_start" not in debug_row(off.step(frame, 0.0))
