"""S14y14 longer hold (hold_ext_s, trial profile s14y10b_u2hold): a right hold that runs out at 2.0 s just after its side was taken on a
strong read (the second right U) goes on to 3.2 s (S14y16; 2.8 s before); a hold on the wrong or an old side still stops at 2.0 s.

The cases are cut from the live debug.csv logs (data/s14y14_u2_hold.csv) and fed frame by frame as in test_s14y14_stale_side. In the live
drive the car stood after the 2.0 s, so the frames after a stop show only that the hold goes on, not what the car would have seen. They end
about 3.0 s after the last trusted frame: the stop at 3.2 s is checked on the made-up runs only."""
import csv
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml

from app.control.pd_image import PDImageConfig, PDImageController
from app.tests.test_edge_track import DC, detection
from app.tests.test_s14y7_pink_elbow import _CFG
from app.tests.test_s14y14_stale_side import FAR_SCALE, feed
from app.vision.edge_track import EdgeTrackConfig, EdgeTracker
from app.vision.lane_detector import DetectorConfig, LaneDetector
from app.vision.lane_state import LaneState

Y10B, U2 = _CFG.format("s14y10b"), _CFG.format("s14y10b_u2hold")
OFF, ON = EdgeTrackConfig.from_yaml(Y10B), EdgeTrackConfig.from_yaml(U2)
KEYS = {"hold_ext_s": 3.2, "hold_ext_side": 1, "hold_ext_ef": 1.4, "hold_ext_age_s": 1.2, "hold_ext_stop_s": 0.5}

CASES = defaultdict(list)
for _r in csv.DictReader(open(Path(__file__).parent / "data" / "s14y14_u2_hold.csv")):
    CASES[_r["case"]].append(_r)
Y10 = EdgeTrackConfig.from_yaml(_CFG.format("s14y10"))                  # 225601 (hand_2018) was driven with s14y10, the rest with s14y10b
BASE = defaultdict(lambda: OFF, hand_2018=Y10)
TRIAL = defaultdict(lambda: ON, hand_2018=replace(Y10, **KEYS))
GOOD = {c: int(c[5:]) for c in CASES if c.startswith("good")}


@pytest.mark.parametrize("case", sorted(CASES))
def test_key_off_is_the_live_drive(case):
    out, rows = feed(CASES[case], BASE[case]), CASES[case][5:]
    assert [out[int(r["frame"])][:2] for r in rows] == [(r["et_mode"], float(r["et_turn"])) for r in rows]


@pytest.mark.parametrize("case", sorted(GOOD))
def test_u2_stop_goes_on_past_2_s(case):
    rows, stop = CASES[case], GOOD[case]
    on, off = feed(rows, ON), feed(rows, OFF)
    t = {int(r["frame"]): float(r["time"]) for r in rows}
    seen = t[max(f for f, o in off.items() if f < stop and o[0] == "pass")]
    assert off[stop - 1][0] == "hold" and off[stop][0] == "stop"
    assert all(on[f] == off[f] for f in on if f < stop)                                   # nothing changes before the 2.0 s
    first_pass = min((f for f, o in on.items() if f > stop and o[0] == "pass"), default=10 ** 9)
    after = [f for f in on if stop <= f < first_pass]
    assert len(after) >= 5
    for f in after:
        assert on[f][:2] == (("hold", 1.0) if t[f] - seen <= 3.2 else ("stop", 1.0)), f


@pytest.mark.parametrize("case, stops", [
    ("f1740", (1786, 1846)),        # old left side at a right U, then a re-lock right after the stop
    ("f919", (1011,)),              # the same in 171110: the hold f919-937 and its continuation f967
    ("e1", (422,)),                 # false flip to the left by the bottle, then 7 reads on that side
    ("f401", (447, 509)),           # flipped late without a right read; f509: a left hold right after the stop
    ("u1_1392", (1392,)),           # right side, but taken 5 s before (U1), the car already out of the lane
    ("hand_2018", (2018,)),         # the car in the user's hand
])
def test_other_holds_still_stop_at_2_s(case, stops):
    on, off = feed(CASES[case], TRIAL[case]), feed(CASES[case], BASE[case])
    assert on == off and all(on[f][0] == "stop" and on[f - 1][0] == "hold" for f in stops)


def run(cfg, side=1.0, ef=3.0, new=5, old_ef=-2.0, t_lost=4.0):
    """40 trusted frames on the other side, `new` on `side` (far centre `ef`), then nothing trusted; [(s since the last trusted, mode)]."""
    det = LaneDetector(DC)
    det._last_polarity = "dark_on_light"
    tr, out, t = EdgeTracker(det, cfg), [], 0.0

    def step(ef, conf):
        b = -ef * 280 * FAR_SCALE / (DC.near_row - DC.far_row)
        s = LaneState(t, np.array([0.0, b, DC.cam_x - b * DC.near_row]), None, None, 280.0, 0.0, 0.0, np.zeros(3), (True,) * 3, 0, conf)
        tr.step(detection(det, st=s), s, t, 280.0)
    for ef_k, conf in [(old_ef * side, 0.8)] * 40 + [(ef * side, 0.8)] * new + [(0.0, 0.1)] * int(t_lost / 0.04):
        step(ef_k, conf)
        if conf < 0.5:
            out.append((round(t - 0.04 * (39 + new), 2), tr.mode, tr.extended))
        t += 0.04
    return out


def last_hold(cfg, **kw):
    return max(t for t, m, _ in run(cfg, **kw) if m == "hold")


@pytest.mark.parametrize("change, kw, longer", [
    ({}, {}, True),
    ({}, {"side": -1.0}, False),                                   # a left hold ...
    ({"hold_ext_side": 0.0}, {"side": -1.0}, True),                # ... only the side key stops it
    ({"hold_ext_side": -1.0}, {"side": -1.0}, True),
    ({}, {"ef": 1.3}, False),                                      # a weak last read ...
    ({"hold_ext_ef": 1.0}, {"ef": 1.3}, True),
    ({}, {"new": 28}, True),                                       # a side taken ~1 s before: inside 1.2 s, outside the old 0.75 s
    ({"hold_ext_age_s": 0.75}, {"new": 28}, False),
    ({}, {"new": 40}, False),                                      # a side taken long before ...
    ({"hold_ext_age_s": 5.0}, {"new": 40}, True),
])
def test_each_condition(change, kw, longer):
    assert last_hold(OFF, **kw) == pytest.approx(2.0, abs=0.041)
    assert last_hold(replace(ON, **change), **kw) == pytest.approx(3.2 if longer else 2.0, abs=0.041)


def test_extended_flag_marks_only_the_frames_past_hold_s():
    out = [(t, m, e) for t, m, e in run(ON) if min(abs(t - 2.0), abs(t - 3.2)) > 0.01]      # not the frames on the limits (rounding)
    assert all(e == (2.0 < t < 3.2) and (m == "hold" or not e) for t, m, e in out) and any(e for *_, e in out)
    assert not any(e for *_, e in run(OFF))


def test_the_car_keeps_the_hold_speed_only_with_the_trial_profile():
    """pd hold_floor_s must be as long as the hold: with 2.0 s the speed falls under standstill (~18 -> 7 %) although the hold goes on."""
    def speed(cfg, t):
        c = PDImageController(PDImageConfig.from_yaml(cfg))
        far = lambda x, conf: LaneState(0.0, np.array([0.0, 0.0, DC.cam_x + x]), None, None, 280.0, x / 280, 0.0,  # noqa: E731
                                        np.zeros(3), (True,) * 3, 0 if conf > 0.5 else 3, conf)
        c.step(far(0.0, 0.9), 0.0)
        return c.step(far(420.0, OFF.hold_conf), t).speed
    assert speed(U2, 1.9) == speed(Y10B, 1.9) == pytest.approx(16.0)
    assert speed(U2, 3.1) == pytest.approx(16.0) and speed(Y10B, 3.1) < 10.0
    assert speed(U2, 3.3) < 10.0


def test_off_by_default_and_only_in_the_trial_profile():
    assert EdgeTrackConfig().hold_ext_s == 0.0
    a, b = (yaml.safe_load(open(p, encoding="utf-8")) for p in (Y10B, U2))
    assert {k: b["edge_track"].pop(k) for k in KEYS} == KEYS
    assert (a["pd"].pop("hold_floor_s"), b["pd"].pop("hold_floor_s")) == (2.0, 3.2)
    assert a == b and DetectorConfig.overrides(Y10B) == DetectorConfig.overrides(U2)
    others = [p for p in Path(U2).parent.glob("tuned*.yaml") if p.name != Path(U2).name]
    assert others and not any("hold_ext" in p.read_text(encoding="utf-8") for p in others)
    prof = yaml.safe_load(open("app/control/config/profiles.yaml", encoding="utf-8"))
    assert prof["default"] == "race_default" and prof["profiles"]["s14y10b_u2hold"]["config"] == U2


def test_log_column_is_in_debug_csv_only():
    from app.pipeline import EDGE_DEBUG, Pipeline, debug_row
    from app.telemetry.recorder import TELEMETRY_HEADER
    assert "et_ext" in EDGE_DEBUG and TELEMETRY_HEADER == ["time", "frame", "wheel", "speed"]
    d = debug_row(Pipeline(edge_cfg=ON).step(np.full((DC.proc_h, DC.proc_w, 3), 200, np.uint8), 0.0))
    assert d["et_ext"] == 0
