"""S14y14 chain_pink (trial profile s14y10b_pink): a dash chain with fewer than 2 dashes on the pink board (floor seams, the foot of
a bottle past its edge) gives no detection, not the edge lines; any other chain stays whole.

The tracker cases are the live logs of data/s14y14_u2_hold.csv (135411 E1: a bottle turned a right hold to the left at f356)."""
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest
import yaml

from app.tests.test_s14y7_pink_elbow import _CFG
from app.tests.test_s14y14_stale_side import feed
from app.tests.test_s14y14_u2_hold import CASES
from app.vision.edge_track import EdgeTrackConfig
from app.vision.lane_detector import DetectorConfig, LaneDetector

Y10B, PINK = _CFG.format("s14y10b"), _CFG.format("s14y10b_pink")
MODEL = (1.8, 180.0)
HUE = 165.0


def hsv(h, s, v):
    return tuple(int(c) for c in cv2.cvtColor(np.uint8([[[h, s, v]]]), cv2.COLOR_HSV2BGR)[0, 0])


BOARD, FLOOR, INK, WHITE = hsv(165, 130, 200), hsv(20, 25, 170), (35, 30, 40), (225, 225, 225)


def frame(edge=0, board=BOARD):
    """The board below image row `edge`, floor above it; a straight dashed centre line that runs on over the edge."""
    im = np.full((360, 640, 3), board, np.uint8)
    im[:edge] = FLOOR
    for y0, y1 in ((330, 350), (296, 308), (272, 281), (255, 262), (242, 247)):
        hw = 0.05 * MODEL[0] * ((y0 + y1) / 2 - 180) + 1
        cv2.rectangle(im, (int(320 - hw), y0), (int(320 + hw), y1), INK, -1)
    return im


def detector(cfg, hue=HUE):
    d = LaneDetector(replace(DetectorConfig.from_yaml(), **DetectorConfig.overrides(cfg)))
    d.polarity, d.board_hue, d._hue_refs = "dark_on_light", hue, [(0.0, 0.0, 0.0)] * d.cfg.guard_ref_frames
    return d


@pytest.mark.parametrize("edge, drop", [(0, False), (268, False), (315, True)])
def test_chain_with_fewer_than_two_dashes_on_the_board_is_dropped(edge, drop):
    """5, 3 and 1 of the 5 dashes on the board: with 2 or more the chain stays whole, never shortened."""
    off, on = (detector(c).detect(frame(edge)) for c in (Y10B, PINK))
    assert not off.chain_drop and off.state is not None and off.state.fallback_tier == 0
    assert on.chain_drop == drop
    if drop:
        assert on.state is None
    else:
        assert np.array_equal(on.state.center_poly, off.state.center_poly) and on.state.confidence == off.state.confidence


@pytest.mark.parametrize("shares, drop", [
    ([0.5, 0.9, 1.0, 1.0], False),      # 125648 f2200: a near dash in the dark image corner, the others on the board
    ([0.99, 0.43, 0.0], True),          # 135411 f354: outer line, bottle, floor seam
    ([1.0, 0.46], True),                # 171110 f175
    ([0.0, 0.0, 0.0], True),
    ([1.0], False),                     # one dash on the board with a flat continuation (dash_turn)
])
def test_all_dashes_of_the_chain_count(shares, drop):
    d = detector(PINK)
    d._board_shares = lambda y, x, model: np.array(shares)
    n = len(shares)
    assert d._off_board(list(range(n)), np.zeros(n), np.zeros(n), MODEL) is drop


def test_no_learnt_hue_no_check():
    """A white board learns no hue: the key changes nothing there."""
    im = frame(315, WHITE)
    off, on = (detector(c, None).detect(im) for c in (Y10B, PINK))
    assert not on.chain_drop and np.array_equal(on.state.center_poly, off.state.center_poly)


def test_a_dash_that_fills_its_window_is_still_on_the_board():
    """The ink is left out by the line mask, not by brightness: a near dash wider than half its window read 0.5-0.6 (125648 f2199)."""
    d = detector(PINK)
    im = frame()
    cv2.rectangle(im, (290, 322), (350, 353), INK, -1)
    d.detect(im)
    share = d._board_shares(np.array([338.0]), np.array([320.0]), MODEL)
    assert share[0] > 0.9


def test_dropped_chains_end_the_false_flip_of_e1():
    """135411 E1: the two votes that turned the hold (f354, f356) came from chains on the bottle and the floor behind it."""
    rows, off = CASES["e1"], EdgeTrackConfig.from_yaml(PINK)
    assert feed(rows, off)[356][:2] == ("hold", -1.0)
    lost = dict(filt_tier="3", filt_conf="0.2", det_tier="", et_n_trusted="0", et_votes="0", et_flip="0", et_mode="hold")
    out = feed([dict(r, **lost) if int(r["frame"]) in (354, 356) else r for r in rows], off)
    assert all(out[f][1] == 1.0 for f in range(350, 361))


def test_off_by_default_and_only_in_the_trial_profile():
    assert DetectorConfig().chain_pink == 0.0
    a, b = (yaml.safe_load(open(p, encoding="utf-8")) for p in (Y10B, PINK))
    assert b["detector"].pop("chain_pink") == 0.7 and a == b
    others = [p for p in Path(PINK).parent.glob("*.yaml") if p.name not in (Path(PINK).name, "profiles.yaml")]
    assert others and not any("chain_pink" in p.read_text(encoding="utf-8") for p in others)
    prof = yaml.safe_load(open("app/control/config/profiles.yaml", encoding="utf-8"))
    assert prof["default"] == "race_default" and prof["profiles"]["s14y10b_pink"]["config"] == PINK


def test_log_column_is_in_debug_csv_only():
    from app.pipeline import EDGE_DEBUG
    from app.telemetry.recorder import TELEMETRY_HEADER
    assert EDGE_DEBUG[-1] == "det_drop" and TELEMETRY_HEADER == ["time", "frame", "wheel", "speed"]
