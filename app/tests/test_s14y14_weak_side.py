"""S14y14 weak side (`weak_ef`): a side set by small offsets on a straight is weak; a hold on it goes by the detector's own reads.

Each case is one hold as in test_s14y14_start_reads: the side before it and the detector's far centre (lane widths) and tier on its grace frames
and its first frame, from debug.csv, or from a video replay of the drive (marked). None = no detection."""
from pathlib import Path

import numpy as np
import pytest
import yaml

from app.tests.test_edge_track import DC
from app.tests.test_s14y14_start_reads import Drive, hold_start
from app.tests.test_s14y7_pink_elbow import _CFG
from app.vision.edge_track import EdgeTrackConfig
from app.vision.lane_detector import DetectorConfig

Y10B, WEAK = _CFG.format("s14y10b"), _CFG.format("s14y10b_weak")
OFF, ON = EdgeTrackConfig.from_yaml(Y10B), EdgeTrackConfig.from_yaml(WEAK)

FLIPS = {
    "203730_f34": (-1, [(0.48, 0), (3.46, 0), (1.74, 0), (4.44, 0)]),
    "203730_f420": (-1, [(2.39, 0), (4.23, 0), (1.96, 1), (1.78, 1)]),
    "203730_f610": (-1, [(1.31, 0), (2.19, 0), (0.29, 0), (2.77, 0)]),
    "203730_f1123": (-1, [(3.79, 0), (4.54, 0), (4.07, 0), (3.66, 0)]),
    "112618_f390": (-1, [(0.64, 0), (1.25, 1), (1.88, 1), (1.73, 1)]),
    "112618_f1776": (-1, [(1.23, 0), (1.32, 0), (1.14, 0), (2.00, 0)]),
}
F1128 = (-1, [(2.13, 0), (2.49, 0), (-1.24, 0), (-1.98, 0)])               # 112930: two stains read as dashes to the left
STAYS = {
    "215836_f469 (replay)": (-1, [(2.7, 0)]),                               # good holds, one false read
    "130923_f312 (replay)": (1, [(-1.6, 0), (0.0, 0)]),
    "225601_f237 (noisy replay)": (-1, [(3.1, 0), (1.8, 0), (-0.9, 0), (0.1, 0)]),   # two false reads, none on this frame
    "nothing seen": (-1, [(None, 9)] * 4),
    "own side": (-1, [(-1.5, 0), (-1.5, 0), (-2.0, 0), (-2.0, 0)]),
    "small reads": (-1, [(0.9, 0)] * 4),
    "one row only": (-1, [(3.0, 2)] * 4),
    "one against one": (-1, [(None, 9), (None, 9), (-1.5, 0), (1.5, 0)]),
}


def aim(out):
    return float(np.sign(round(out.center_x(DC.far_row) - DC.cam_x, 6)))


def flipped_reads(side, reads, mirror):
    return side * mirror, [(None if ef is None else ef * mirror, tier) for ef, tier in reads]


@pytest.mark.parametrize("mirror", [1, -1])
@pytest.mark.parametrize("case", sorted(FLIPS) + sorted(STAYS))
def test_hold_on_a_weak_side(case, mirror):
    side, reads = flipped_reads(*{**FLIPS, **STAYS}[case], mirror)
    want = -side if case in FLIPS else side
    d, out = hold_start(ON, side, reads)
    assert d.tr.weak_flip == (case in FLIPS) and d.tr.turn == want == aim(out) and not d.tr.undecided
    d0, out0 = hold_start(OFF, side, reads)
    assert d0.tr.turn == side == aim(out0) and not d0.tr.weak_flip


@pytest.mark.parametrize("mirror", [1, -1])
def test_contradicting_reads_go_straight_until_decided(mirror):
    """112930 f1128-1130, live reads: straight for two frames, then right."""
    d, out = hold_start(ON, *flipped_reads(*F1128, mirror))
    assert d.tr.undecided and aim(out) == 0.0
    assert aim(d.refused(2.98 * mirror, 0)) == 0.0
    assert aim(d.refused(3.20 * mirror, 0)) == mirror and d.tr.weak_flip and not d.tr.undecided
    assert aim(d.refused(-3.0 * mirror, 0)) == mirror                       # decided once: later reads do not turn it back


def test_undecided_can_go_back_to_the_old_side():
    d, _ = hold_start(ON, *F1128)
    d.refused(-2.0, 0)
    assert d.tr.undecided
    assert aim(d.refused(-2.0, 0)) == -1.0 and not d.tr.undecided and not d.tr.weak_flip


def test_undecided_without_reads_stops_after_hold_s():
    d, _ = hold_start(ON, *F1128)
    t0 = d.tr.t_seen
    while d.tr.mode == "hold":
        out = d.refused(None, 9)
        assert aim(out) == 0.0 and d.t < t0 + ON.hold_s + 0.1
    assert d.tr.mode == "stop" and out.confidence == 0.0 and not d.tr.undecided


@pytest.mark.parametrize("efs, weak", [([-1.2, -1.1], False), ([-1.04, -0.88, -0.74], True), ([-1.2, -0.5, -1.2], True), ([1.2, 1.2], True)])
def test_what_makes_a_side_strong(efs, weak):
    """112930 f1117-1119: one frame at -1.04 on the straight is no bend."""
    d = Drive(ON, -1)
    for ef in efs:
        d.trusted(ef)
    assert d.tr.turn == -1.0 and d.tr.weak == weak


def test_a_strong_side_is_held_as_before():
    """203730 f715 (S entry): the old side comes from a real bend, the rule does not touch it."""
    d = Drive(ON, 1)
    for ef in (2.2, 1.9, 1.2, 0.8):
        d.trusted(ef)
    for ef in (-0.24, -1.004, -1.56, -2.11):
        out = d.refused(ef, 0)
    assert d.tr.mode == "hold" and d.tr.turn == 1.0 == aim(out) and not d.tr.undecided


def test_small_offsets_make_a_strong_side_weak_again_when_they_change_it():
    d = Drive(ON, 1)
    d.trusted(1.5), d.trusted(1.5)
    assert not d.tr.weak
    for _ in range(3):
        d.trusted(-0.3)
    assert d.tr.turn == -1.0 and d.tr.weak


@pytest.mark.parametrize("other", [{"start_reads": 2}, {"stale_last_ef": 0.3}])
def test_not_together_with_the_other_side_rules(other):
    with pytest.raises(ValueError, match="weak_ef"):
        EdgeTrackConfig(weak_ef=1.0, **other)


def test_off_by_default_and_only_in_the_trial_profile():
    assert EdgeTrackConfig().weak_ef == 0 and OFF.weak_ef == 0
    a, b = (yaml.safe_load(Path(p).read_text(encoding="utf-8")) for p in (Y10B, WEAK))
    assert b["edge_track"].pop("weak_ef") == 1.0 and a == b
    assert DetectorConfig.overrides(Y10B) == DetectorConfig.overrides(WEAK)
    others = [p for p in Path(WEAK).parent.glob("tuned*.yaml") if p.name != Path(WEAK).name]
    assert others and not any("weak_ef" in p.read_text(encoding="utf-8") for p in others)
    prof = yaml.safe_load(Path("app/control/config/profiles.yaml").read_text(encoding="utf-8"))
    assert prof["default"] == "race_default" and prof["profiles"]["s14y10b_weak"]["config"] == WEAK


def test_log_columns_in_this_profile_only():
    from app.pipeline import EDGE_DEBUG, WEAK_DEBUG, Pipeline, debug_row
    from app.web.server import controller_cfgs
    frame = np.full((DC.proc_h, DC.proc_w, 3), 200, np.uint8)
    on, off = (Pipeline(**controller_cfgs(Path(p), "pd")) for p in (WEAK, Y10B))
    assert on.debug_fields() == EDGE_DEBUG + WEAK_DEBUG and off.debug_fields() == EDGE_DEBUG
    assert debug_row(on.step(frame, 0.0))["et_wside"] == 0 and "et_wside" not in debug_row(off.step(frame, 0.0))
