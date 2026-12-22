"""S14y14 stale side (option 2, rule B): a hold about to start on the old side takes the side of the last trusted reads.

The cases are cut from the live debug.csv logs (data/s14y14_u2_side.csv), fed frame by frame into the tracker: 125648 f1740 and
171110 f919 (U2 entries, full LEFT hold at a right U), 171110 f401 (no right reads: not caught), 135411 f450 (car just put back by hand
after a STOP). The filter's far centre is rebuilt from lateral_err / heading_err / kappa_near / lane_width: those logs have no `filt_ef`."""
import csv
import math
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml

from app.tests.test_edge_track import DC, detection
from app.tests.test_s14y7_pink_elbow import _CFG
from app.vision.edge_track import EdgeTrackConfig, EdgeTracker
from app.vision.lane_detector import DetectorConfig, LaneDetector
from app.vision.lane_state import LaneState, describe_poly

Y10B, SIDE = _CFG.format("s14y10b"), _CFG.format("s14y10b_side")
OFF, ON = EdgeTrackConfig.from_yaml(Y10B), EdgeTrackConfig.from_yaml(SIDE)
KEYS = {"stale_last_ef": 0.3, "stale_first_ef": 0.1, "stale_window_s": 0.3, "stale_stop_s": 0.5}
FAR_SCALE = (DC.far_row - DC.vp_y) / (DC.near_row - DC.vp_y)

CASES = defaultdict(list)
for _r in csv.DictReader(open(Path(__file__).parent / "data" / "s14y14_u2_side.csv")):
    CASES[_r["case"]].append(_r)


def rebuilt_poly(lat, heading, kappa_near, width):
    """x(y) of the centre from the logged columns (inverse of `describe_poly`)."""
    s = -math.tan(heading)
    a = 0.5 * kappa_near * (1.0 + s * s) ** 1.5 / width
    b = s - 2.0 * a * DC.near_row
    return np.array([a, b, DC.cam_x + lat * width - a * DC.near_row ** 2 - b * DC.near_row])


def ef_of(poly, width):
    return (np.polyval(poly, DC.far_row) - DC.cam_x) / (width * FAR_SCALE)


def feed(rows, cfg, tscale=1.0):
    """Tracker output per logged frame. A frame that is not `pass` has no logged centre: straight ahead, or 3 lane widths on the
    side its vote shows; one the live tracker refused in spite of its confidence (reach / off_lat) gets a near centre off the board."""
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr, out, votes, turn = EdgeTracker(det, cfg), {}, 0, 0.0
    for r in rows:
        t, w, n, conf = float(r["time"]) * tscale, float(r["lane_width"]), int(r["et_n_trusted"]), float(r["filt_conf"])
        ft, v = int(r["filt_tier"]), int(r["et_votes"])
        if r["et_mode"] == "pass":
            poly = rebuilt_poly(*(float(r[k]) for k in ("lateral_err", "heading_err", "kappa_near")), w)
        else:
            ef = -3.0 * turn if r["et_flip"] == "1" or v > votes else 0.0
            lat = 1.6 if n == 0 and ft == 0 and conf >= cfg.conf_trust else 0.0
            b = (lat * w - ef * w * FAR_SCALE) / (DC.near_row - DC.far_row)
            poly = np.array([0.0, b, DC.cam_x + lat * w - b * DC.near_row])
        votes, turn = v, float(r["et_turn"])
        lat = (np.polyval(poly, DC.near_row) - DC.cam_x) / w
        s = LaneState(t, poly, None, None, w, lat, 0.0, np.zeros(3), (n > 0, True, n > 0), ft, conf)
        ds = replace(s, fallback_tier=int(r["det_tier"])) if r["det_tier"] else None
        res = tr.step(detection(det, st=ds), s, t, w)
        out[int(r["frame"])] = (tr.mode, tr.turn, tr.stale_flip, res.center_x(DC.far_row) - DC.cam_x, tr.last_ef)
    return out


@pytest.mark.parametrize("case", sorted(CASES))
def test_key_off_is_the_live_drive(case):
    """The fed tracker with s14y10b goes through the live modes and sides, frame by frame (from the first settled frame on)."""
    out = feed(CASES[case], OFF)
    rows = CASES[case][5:]
    assert [out[int(r["frame"])][:2] for r in rows] == [(r["et_mode"], float(r["et_turn"])) for r in rows]
    assert not any(o[2] for o in out.values())


@pytest.mark.parametrize("case, frame", [("f1740", 1740), ("f919", 919)])
def test_u2_entry_holds_right(case, frame):
    out = feed(CASES[case], ON)
    assert [f for f, o in out.items() if o[2]] == [frame]
    assert out[frame][0] == "hold" and out[frame][1] == 1.0 and out[frame][3] > 0       # full right
    assert feed(CASES[case], OFF)[frame][1] == -1.0                                      # without the rule: full left


def test_f401_without_right_reads_is_not_caught():
    on, off = feed(CASES["f401"], ON), feed(CASES["f401"], OFF)
    assert on == off and not any(o[2] for o in on.values())
    assert on[402][1] == -1.0 and on[403][1] == 1.0                                      # the S14o2 votes flip it, as live


def test_f450_is_blocked_only_by_the_stop_guard():
    assert feed(CASES["f450"], ON) == feed(CASES["f450"], OFF)
    out = feed(CASES["f450"], replace(ON, stale_stop_s=0.0))
    assert [f for f, o in out.items() if o[2]] == [450]


@pytest.mark.parametrize("scale, caught", [(1.0, True), (1.2, True), (1.35, False), (2.0, False)])
def test_low_frame_rate_misses_and_stays_as_before(scale, caught):
    """The window is time, the grace is frames: the logs run at 25 fps, below ~20 fps the first right read falls out of the 0.3 s."""
    for case in ("f1740", "f919"):
        on, off = feed(CASES[case], ON, scale), feed(CASES[case], OFF, scale)
        assert any(o[2] for o in on.values()) == caught
        assert caught or on == off


def test_raw_far_centre_is_the_rebuilt_one():
    det = LaneDetector(DC)
    tr, rng = EdgeTracker(det, ON), np.random.default_rng(0)
    for _ in range(50):
        w = rng.uniform(200, 400)
        poly = np.array([rng.uniform(-0.01, 0.01), rng.uniform(-3, 3), 0.0])
        poly[2] = DC.cam_x + rng.uniform(-0.8, 0.8) * w - np.polyval(poly, DC.near_row)
        a = w / (DC.near_row - DC.vp_y)
        lat, head, kap = describe_poly(poly, DC.near_row, DC.mid_row, DC.far_row, DC.cam_x, w, lambda y: a * (y - DC.vp_y))
        s = LaneState(0.0, poly, None, None, w, lat, head, kap, (True, True, True), 0, 0.8)
        assert tr.raw_ef(s, w) == pytest.approx(ef_of(rebuilt_poly(lat, head, kap[0], w), w), abs=1e-9)
    assert tr.raw_ef(None, 300.0) is None
    r = next(r for r in CASES["f1740"] if r["frame"] == "1736")          # and the tracker's own last_ef on a live frame
    want = ef_of(rebuilt_poly(*(float(r[k]) for k in ("lateral_err", "heading_err", "kappa_near", "lane_width"))), float(r["lane_width"]))
    assert feed(CASES["f1740"], ON)[1736][4] == pytest.approx(want, abs=1e-9) and want == pytest.approx(0.69, abs=0.01)


def test_one_far_read_does_not_flip():
    """171110 f163: a single trusted read on the other side (the bottle) before the hold."""
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr = EdgeTracker(det, ON)

    def step(t, ef, conf):
        b = -ef * 280 * FAR_SCALE / (DC.near_row - DC.far_row)
        s = LaneState(t, np.array([0.0, b, DC.cam_x - b * DC.near_row]), None, None, 280.0, 0.0, 0.0, np.zeros(3), (True,) * 3, 0, conf)
        tr.step(detection(det, st=s), s, t, 280.0)
    for k in range(5):
        step(0.04 * k, 2.0, 0.8)
    step(0.20, -1.28, 0.8)
    for k in range(4):
        step(0.24 + 0.04 * k, 0.0, 0.1)
    assert tr.mode == "hold" and tr.turn == 1.0 and not tr.stale_flip


def test_off_by_default_and_only_in_the_trial_profile():
    assert EdgeTrackConfig().stale_last_ef == 0.0
    a, b = yaml.safe_load(open(Y10B)), yaml.safe_load(open(SIDE))
    assert {k: b["edge_track"].pop(k) for k in KEYS} == KEYS
    assert a == b and DetectorConfig.overrides(Y10B) == DetectorConfig.overrides(SIDE)
    others = [p for p in Path(SIDE).parent.glob("tuned*.yaml") if p.name != Path(SIDE).name]
    assert others and not any("stale_last_ef" in p.read_text(encoding="utf-8") for p in others)
    prof = yaml.safe_load(open("app/control/config/profiles.yaml", encoding="utf-8"))
    assert prof["default"] == "race_default" and prof["profiles"]["s14y10b_side"]["config"] == SIDE


def test_log_columns_are_in_debug_csv_only():
    from app.pipeline import EDGE_DEBUG, Pipeline, debug_row
    from app.telemetry.recorder import TELEMETRY_HEADER
    new = {"filt_ef", "det_ef", "et_stale"}
    assert TELEMETRY_HEADER == ["time", "frame", "wheel", "speed"] and new <= set(EDGE_DEBUG)
    pipe = Pipeline(edge_cfg=ON)
    d = debug_row(pipe.step(np.full((DC.proc_h, DC.proc_w, 3), 200, np.uint8), 0.0))
    assert new <= set(d) and d["et_stale"] == 0
