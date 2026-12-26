"""S14y14 flip wait (`flip_wait_s`): a vote flip waits while the detector's last strong read on the current side is at most 0.25 s old.

The cases are cut from the live debug.csv logs (data/s14y14_flip_wait.csv) and fed frame by frame: the two false flips in the middle of a right
U (163157 f1395 in a hold, 134126 f207 in pass = an exit) and two good ones (193813 f247, 134126 f532). After a flip that does not
happen the live log is another drive's, so only the frames up to it are compared."""
import csv
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml

from app.tests.test_edge_track import DC, detection
from app.tests.test_s14y7_pink_elbow import _CFG
from app.tests.test_s14y14_stale_side import FAR_SCALE, rebuilt_poly
from app.vision.edge_track import EdgeTrackConfig, EdgeTracker
from app.vision.lane_detector import DetectorConfig, LaneDetector
from app.vision.lane_state import LaneState

Y10B, WAIT = _CFG.format("s14y10b"), _CFG.format("s14y10b_wait")
SW33 = _CFG.format("s14y10b_sw33")      # speed trial: start + wait + v_max 33
OFF, ON = EdgeTrackConfig.from_yaml(Y10B), EdgeTrackConfig.from_yaml(WAIT)

CASES = defaultdict(list)
for _r in csv.DictReader(open(Path(__file__).parent / "data" / "s14y14_flip_wait.csv")):
    CASES[_r["case"]].append(_r)


def line(ef, lat, w):
    """A straight centre with this far centre and near offset (lane widths)."""
    b = (lat - ef * FAR_SCALE) * w / (DC.near_row - DC.far_row)
    return np.array([0.0, b, DC.cam_x + lat * w - b * DC.near_row])


def feed(rows, cfg):
    """{frame: (mode, turn, flipped, held back)}. The filter's and the detector's far centres are the logged ones. In a hold the filter's near
    offset is not logged: 0, or out on the read's side where the live tracker refused the read (reach / off_lat guard)."""
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr, out, votes, turn = EdgeTracker(det, cfg), {}, 0, 0.0
    for r in rows:
        t, w, n, conf, ft = float(r["time"]), float(r["lane_width"]), int(r["et_n_trusted"]), float(r["filt_conf"]), int(r["filt_tier"])
        ef, v = float(r["filt_ef"]), int(r["et_votes"])
        if r["et_mode"] == "pass":
            poly = rebuilt_poly(*(float(r[k]) for k in ("lateral_err", "heading_err", "kappa_near")), w)
        else:
            voted = r["et_flip"] == "1" or v > votes
            refused = ft == 0 and r["det_tier"] == "0" and conf >= cfg.flip_conf and ef * turn <= -cfg.flip_ef and not voted
            untrusted = n == 0 and ft == 0 and conf >= cfg.conf_trust
            poly = line(ef, (1.6 if untrusted else 0.5 if refused else 0.0) * np.sign(ef), w)
        votes, turn = v, float(r["et_turn"])
        lat = (np.polyval(poly, DC.near_row) - DC.cam_x) / w
        s = LaneState(t, poly, None, None, w, lat, 0.0, np.zeros(3), (n > 0, True, n > 0), ft, conf)
        ds = replace(s, center_poly=line(float(r["det_ef"]), 0.0, w), fallback_tier=int(r["det_tier"])) if r["det_tier"] else None
        tr.step(detection(det, st=ds), s, t, w)
        out[int(r["frame"])] = (tr.mode, tr.turn, tr.flipped, tr.flip_waits)
    return out


@pytest.mark.parametrize("case", sorted(CASES))
def test_key_off_is_the_live_drive(case):
    out, rows = feed(CASES[case], OFF), CASES[case][5:]
    assert [out[int(r["frame"])] for r in rows] == [(r["et_mode"], float(r["et_turn"]), r["et_flip"] == "1", False) for r in rows]


@pytest.mark.parametrize("case", ["false_1395", "false_207"])
def test_false_flip_is_held_back(case):
    f, on, off = int(case.split("_")[1]), feed(CASES[case], ON), feed(CASES[case], OFF)
    assert off[f][1:3] == (-1.0, True)
    assert on[f][1:] == (1.0, False, True)
    assert all(on[k] == off[k] for k in on if k < f)
    assert all(on[k][1] == 1.0 for k in on if k >= f)          # and the hold after it stays on the bend's side


def test_good_flip_one_frame_later():
    on, off = feed(CASES["good_247"], ON), feed(CASES["good_247"], OFF)
    assert [k for k in on if on[k][:2] != off[k][:2]] == [247] and on[247][3]     # f248: `turn_confirm` takes the side


def test_good_flip_in_a_hold_unchanged():
    assert feed(CASES["good_532"], ON) == feed(CASES["good_532"], OFF)


@pytest.mark.parametrize("side", [1.0, -1.0])
def test_both_sides_and_the_time(side):
    """Votes against `side` 0.12 s after its last strong read wait; the first vote more than 0.25 s after it flips."""
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr, t, w = EdgeTracker(det, ON), 0.0, 280.0

    def step(ef, conf=0.8, det_ef=None, tier=0):
        nonlocal t
        t += 0.04
        s = LaneState(t, line(ef * side, 0.0, w), None, None, w, 0.0, 0.0, np.zeros(3), (True,) * 3, tier, conf)
        ds = replace(s, center_poly=line((ef if det_ef is None else det_ef) * side, 0.0, w), fallback_tier=0)
        tr.step(detection(det, st=ds), s, t, w)
    for _ in range(10):
        step(2.0)
    step(0.4, conf=0.4)                                          # accepted, weak: the bend seems to end
    step(0.4, conf=0.1, det_ef=3.0, tier=3)                      # the filter refuses the strong read
    step(-1.5, conf=0.4), step(-1.5, conf=0.4), step(-1.5, conf=0.4)
    assert tr.flip_waits and tr.turn == side
    for _ in range(4):
        step(-1.5, conf=0.4)
    assert tr.turn == -side


def test_off_by_default_and_only_in_the_trial_profiles():
    assert EdgeTrackConfig().flip_wait_s == 0 and OFF.flip_wait_s == 0
    a, b = (yaml.safe_load(Path(p).read_text(encoding="utf-8")) for p in (Y10B, WAIT))
    assert b["edge_track"].pop("flip_wait_s") == 0.25 and a == b
    assert DetectorConfig.overrides(Y10B) == DetectorConfig.overrides(WAIT)
    others = [p for p in Path(WAIT).parent.glob("tuned*.yaml") if p.name not in (Path(WAIT).name, Path(SW33).name)]
    assert others and not any("flip_wait_s" in p.read_text(encoding="utf-8") for p in others)
    prof = yaml.safe_load(Path("app/control/config/profiles.yaml").read_text(encoding="utf-8"))
    assert prof["default"] == "race_default" and prof["profiles"]["s14y10b_wait"]["config"] == WAIT


def test_speed_trial_is_wait_plus_start_plus_v_max():
    a, b = (yaml.safe_load(Path(p).read_text(encoding="utf-8")) for p in (WAIT, SW33))
    assert b["edge_track"].pop("start_reads") == 2 and (a["pd"].pop("v_max"), b["pd"].pop("v_max")) == (30.0, 33.0) and a == b
    assert DetectorConfig.overrides(WAIT) == DetectorConfig.overrides(SW33)
    prof = yaml.safe_load(Path("app/control/config/profiles.yaml").read_text(encoding="utf-8"))
    assert prof["profiles"]["s14y10b_sw33"]["config"] == SW33


def test_log_column_in_this_profile_only():
    from app.pipeline import EDGE_DEBUG, WAIT_DEBUG, Pipeline, debug_row
    from app.web.server import controller_cfgs
    frame = np.full((DC.proc_h, DC.proc_w, 3), 200, np.uint8)
    on, off = (Pipeline(**controller_cfgs(Path(p), "pd")) for p in (WAIT, Y10B))
    assert on.debug_fields() == EDGE_DEBUG + WAIT_DEBUG and off.debug_fields() == EDGE_DEBUG
    assert debug_row(on.step(frame, 0.0))["et_wait"] == 0 and "et_wait" not in debug_row(off.step(frame, 0.0))
