"""S14y10b trial (block 6, drive 225601 of 2026-12-21): the zig-zag in the bottom-right corner was 5 holds of 3 frames at full
lock, each started by one rejected filter frame inside the bend (last trusted |e_far| >= grace_ef_max 0.8). s14y10b = s14y10 +
grace_ef_max 3.0 + grace_side: the S14x grace also covers bends. No code change; s14y10 stays as driven."""
from dataclasses import fields

import pytest
import yaml

from app.tests.test_edge_track import DC, GRACE_CFG, WIDTH, _grace_tracker, lost_frame
from app.tests.test_s14y7_pink_elbow import _CFG
from app.vision.edge_track import GRACE, HOLD, PASS, EdgeTrackConfig
from app.vision.lane_detector import DetectorConfig

Y10, Y10B = _CFG.format("s14y10"), _CFG.format("s14y10b")


def test_s14y10b_is_s14y10_plus_two_edge_keys():
    a, b = yaml.safe_load(open(Y10)), yaml.safe_load(open(Y10B))
    assert a["edge_track"]["grace_ef_max"] == 0.8 and "grace_side" not in a["edge_track"]
    assert b["edge_track"].pop("grace_ef_max") == 3.0 and b["edge_track"].pop("grace_side") is True
    a["edge_track"].pop("grace_ef_max")
    assert a == b                                           # nothing else differs (detector, pd, selector)
    assert DetectorConfig.overrides(Y10) == DetectorConfig.overrides(Y10B)


def test_profile_is_listed_and_not_race_default():
    p = yaml.safe_load(open("app/control/config/profiles.yaml"))
    prof = p["profiles"] if "profiles" in p else p
    assert prof["s14y10b"]["config"].endswith("tuned_real_comp_crawl_s14y10b.yaml")
    assert p["default"] == "race_default" and prof["race_default"]["config"] != prof["s14y10b"]["config"]


@pytest.mark.parametrize("ef", [-1.3, -2.5])
def test_one_rejected_frame_in_a_bend_is_a_grace_not_a_full_lock(ef):
    cfg = EdgeTrackConfig.from_yaml(Y10B)
    det, tr, s = _grace_tracker(cfg, ef)                    # trusted left bend, last centre ef lane widths left
    out = lost_frame(det, tr, 0.08, lines=())
    assert tr.mode == GRACE and out.fallback_tier == 2
    assert out.center_x(DC.far_row) == pytest.approx(s.center_x(DC.far_row))   # keeps the bend's centre
    tr.step(*_trusted(det, s), 0.12, WIDTH)
    assert tr.mode == PASS                                  # one trusted frame ends it, no 3-frame hold


def test_with_s14y10_the_same_frame_starts_a_hold():
    det, tr, _ = _grace_tracker(EdgeTrackConfig.from_yaml(Y10), -1.3)
    lost_frame(det, tr, 0.08, lines=())
    assert tr.mode == HOLD


def test_a_long_dropout_in_a_bend_still_holds_after_the_grace():
    cfg = EdgeTrackConfig.from_yaml(Y10B)
    det, tr, _ = _grace_tracker(cfg, -1.3)
    modes = [(lost_frame(det, tr, 0.08 + 0.04 * k, lines=()), tr.mode)[1] for k in range(cfg.hold_grace + 1)]
    assert modes == [GRACE] * cfg.hold_grace + [HOLD]


def _trusted(det, s):
    from app.tests.test_edge_track import detection
    return detection(det, st=s), s


def test_defaults_unchanged():
    d = EdgeTrackConfig()
    assert d.grace_ef_max == 0.5 and d.grace_side is False   # code defaults: untouched
    assert {f.name for f in fields(EdgeTrackConfig)} >= {"grace_ef_max", "grace_side", "hold_grace"}
    assert GRACE_CFG.grace_ef_max == 0.5
