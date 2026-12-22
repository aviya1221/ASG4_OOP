"""S14y10: specks of a worn outer line are not a turn (car block 2026-12-14, full left lock in a right U). Off by default:
dash_tail_half. The node geometry is drive 1's frame at 17.30 s (the frames show people, so only the numbers are used)."""
from dataclasses import replace

import pytest

from app.control.pd_image import PDImageConfig
from app.tests.test_s14y7_pink_elbow import _CFG
from app.tests.test_s14y9_pink_uturn import _chain, _mirror
from app.vision.edge_track import EdgeTrackConfig
from app.vision.lane_detector import DetectorConfig

M = (0.87 * 2.47, 164.0)
# image y, x, axis deg, half length: pieces of the outer line inside its worn stretch
SPECKS = ((292, 428, 40, 0.02), (291.5, 400, 80, 0.04), (291.2, 367, 86, 0.04))
DASHES = ((330, 300, 72, 0.15), (318, 400, 80, 0.15), (312, 520, 85, 0.15))


def test_default_is_off():
    assert DetectorConfig().dash_tail_half == 0.0


@pytest.mark.parametrize("flip", [False, True])
def test_specks_are_no_turn(flip):
    nodes, side = (_mirror(SPECKS), 1.0) if flip else (SPECKS, -1.0)
    det, old = _chain(nodes, M, dash_turn=True)
    assert old and det._turn_tail[2] == side                   # before: a hard turn to the next speck's side
    det, new = _chain(nodes, M, dash_turn=True, dash_tail_half=0.12)
    assert new == [] and det._turn_tail is None


@pytest.mark.parametrize("flip", [False, True])
def test_real_dashes_still_turn(flip):
    nodes, side = (_mirror(DASHES), -1.0) if flip else (DASHES, 1.0)
    a, b = (_chain(nodes, (2.0, 179.3), dash_turn=True, dash_tail_half=h) for h in (0.0, 0.12))
    assert a[1] == b[1] and b[0]._turn_tail == a[0]._turn_tail and b[0]._turn_tail[2] == side


def test_candidate_is_s14y9_plus_the_new_keys():
    """hold_start_votes / hold_width_ratio (test_s14y10_hold_end.py) are in s14y10 only, not in the older hold19 variant."""
    y9, y10, h19 = (_CFG.format(n) for n in ("s14y9", "s14y10", "s14y10_hold19"))
    assert DetectorConfig.overrides(y10) == {**DetectorConfig.overrides(y9), "dash_tail_half": 0.12, "hold_start_votes": 2, "line_local_rel": 0.75}
    assert EdgeTrackConfig.from_yaml(y10) == replace(EdgeTrackConfig.from_yaml(y9), reach_ef=1.4, reach_lat=0.5,
                                                     hold_reach_ef=1.0, hold_reach_lat=0.2, hold_reach_s=0.4,
                                                     hold_width_ratio=1.33)
    assert PDImageConfig.from_yaml(y10) == replace(PDImageConfig.from_yaml(y9), v_min=19.0)
    assert PDImageConfig.from_yaml(h19) == replace(PDImageConfig.from_yaml(y10), hold_v_floor=19.0)   # the A/B: one key
    assert {**DetectorConfig.overrides(h19), "hold_start_votes": 2, "line_local_rel": 0.75} == DetectorConfig.overrides(y10)
    assert replace(EdgeTrackConfig.from_yaml(h19), hold_width_ratio=1.33) == EdgeTrackConfig.from_yaml(y10)
