"""S14y14 latch v3 (pd lock_guard, trial profile s14y10b_latch3): full right lock is kept through a sudden collapse of e_far mid-U.

Data: live logs, new car on the pink board. e3e4 = 135411 f660-999, two false releases in one U each; u1 = 171110 f1230-1359, a
false release with one misread to the left (f1335); exit = 225601 f1560-1799, the real end of a U. The lane states are rebuilt
from debug.csv and go through the real PD, re-lock ramp and command history (open loop: the car does not react)."""
import csv
import math
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml

from app.control.lock_guard import HeadingEstimator, LockGuard
from app.control.pd_image import PDImageConfig
from app.pipeline import EDGE_DEBUG, GUARD_DEBUG, Pipeline
from app.sim.vehicle import CarParams, Vehicle, car_yaml_path
from app.telemetry.recorder import TELEMETRY_HEADER
from app.vision.lane_state import LaneState
from app.web.server import controller_cfgs

_CFG = "app/control/config/tuned_real_comp_crawl_{}.yaml"
Y10B, V3 = _CFG.format("s14y10b"), _CFG.format("s14y10b_latch3")
NEW_CAR = CarParams.from_yaml(car_yaml_path("real_pink_new"))
CASES = defaultdict(list)
for _r in csv.DictReader(open(Path(__file__).parent / "data" / "s14y14_lock_guard.csv")):
    CASES[_r["case"]].append(_r)


def lane(r, pd):
    lw, s0 = float(r["lane_width"]), -math.tan(float(r["heading_err"]))
    a = float(r["kappa_near"]) / lw * (1 + s0 * s0) ** 1.5 / 2
    y0 = pd.near_row
    b = s0 - 2 * a * y0
    poly = np.array([a, b, pd.cam_x + float(r["lateral_err"]) * lw - a * y0 * y0 - b * y0])
    return LaneState(float(r["time"]), poly, None, None, lw, float(r["lateral_err"]), float(r["heading_err"]),
                     np.array([float(r[k]) for k in ("kappa_near", "kappa_mid", "kappa_far")]), (1, 1, 1),
                     int(r["tier"]), float(r["confidence"]))


def drive(case, cfg, speed_scale=1.0):
    """frame -> (wheel, guard on)"""
    p = Pipeline(**controller_cfgs(Path(cfg), "pd"))
    pd, out, mode = p.controller, {}, None
    if pd.guard is not None:
        pd.guard.heading.car = replace(NEW_CAR, speed_scale=speed_scale)
    for r in CASES[case]:
        if mode not in (None, r["et_mode"]):
            pd.reset_derivative()
        mode = pd.track_mode = r["et_mode"]
        cmd = p.selector.step(lane(r, pd), None, None, float(r["time"])).cmd
        out[int(r["frame"])] = (cmd.wheel, pd.guard is not None and pd.guard.on)
    return out


@pytest.mark.parametrize("case", sorted(CASES))
def test_guard_off_is_the_live_drive(case):
    out = drive(case, Y10B)
    d = [abs(out[int(r["frame"])][0] - float(r["wheel"])) for r in CASES[case][30:]]
    assert np.percentile(d, 95) < 1.0


@pytest.mark.parametrize("case, frames, low_before", [("e3e4", range(748, 753), 60), ("e3e4", range(760, 765), 60),
                                                      ("e3e4", range(952, 971), 40), ("u1", range(1326, 1330), 70),
                                                      ("u1", range(1335, 1339), 50)])
def test_mid_u_releases_are_held(case, frames, low_before):
    off, on = drive(case, Y10B), drive(case, V3)
    assert min(off[f][0] for f in frames) < low_before
    assert all(on[f][0] == 100.0 for f in frames)


@pytest.mark.parametrize("scale", [1.0, 1.2])
def test_a_real_exit_is_left_alone(scale):
    off, on = drive("exit", Y10B), drive("exit", V3, scale)
    assert not any(g for _, g in on.values()) and off == {f: (w, False) for f, (w, _) in on.items()}


def test_false_start_on_a_faster_car_ends_on_two_left_reads():
    """The model 20 % too slow: the guard starts at the real exit (f1765) and must let go long before 150 deg."""
    on = [f for f, (_, g) in drive("exit", V3, 0.8).items() if g]
    assert 0 < len(on) <= 16 and min(on) == 1765


# ---- the rule by itself ----
def guard(**kw):
    return LockGuard(replace(PDImageConfig(), lock_guard=1.0, **kw), NEW_CAR)


def feed(g, rows, t=0.0, dt=0.033):
    """rows: (wheel, e_far, conf, mode); the wheel the guard returns is sent at speed 28."""
    out = []
    for w, e, conf, mode in rows:
        w = g.step(w, e, conf, mode, t)
        g.heading.push(t, w, 28.0)
        out.append(w)
        t += dt
    return out


LOCK = [(100.0, 1.4, 0.9, "pass")] * 32       # ~1 s of full right lock: 40-60 deg
FALL = [(60.0, 0.1, 0.9, "pass")]


def test_collapse_after_a_lock_is_held():
    g = guard()
    assert feed(g, LOCK + FALL * 3)[-3:] == [100.0] * 3
    assert 20 < g.turned < 100


@pytest.mark.parametrize("rows", [
    LOCK[:5] + FALL,                                                                      # hardly turned
    LOCK * 4 + FALL,                                                                      # turned too far
    LOCK + [(95.0 - 5 * i, 1.4 - 0.15 * i, 0.9, "pass") for i in range(8)],               # a gradual fall = a real exit
    LOCK + [(60.0, 0.1, 0.3, "pass")],                                                    # not trusted
    LOCK + [(20.0, -1.3, 0.9, "pass")],                                                   # a clear left bend
    [(100.0, 1.4, 0.2, "hold")] * 32 + FALL,                                              # first read after a hold
    [(0.0, -1.4, 0.9, "pass")] * 32 + [(40.0, -0.1, 0.9, "pass")],                        # a left lock
])
def test_guard_does_not_start(rows):
    g = guard()
    assert feed(g, rows) == [r[0] for r in rows] and not g.on


def test_two_left_reads_end_it_and_grace_does_not_start_over():
    left, grace = (0.0, -1.5, 0.9, "pass"), (0.0, -1.5, 0.3, "grace")
    assert feed(guard(), LOCK + FALL + [left, (60.0, 0.1, 0.9, "pass"), left])[-3:] == [100.0] * 3     # one misread
    assert feed(guard(), LOCK + FALL + [left, grace, left])[-3:] == [100.0, 100.0, 0.0]


def test_ends_at_150_deg_and_on_a_stop():
    g = guard()
    out = feed(g, LOCK + FALL * 120)
    n = out.index(60.0, len(LOCK))
    assert not g.on and n > len(LOCK) + 5 and set(out[n:]) == {60.0}
    for end in ((60.0, 0.1, 0.9, "stop"), (60.0, 0.1, 0.0, "pass")):
        assert feed(guard(), LOCK + FALL + [end])[-1] == 60.0


def test_heading_model_is_the_sim_car():
    h, v = HeadingEstimator(NEW_CAR), Vehicle(NEW_CAR)
    h.at(0.0)
    for i in range(150):
        t, w, s = i * 0.04, (100.0 if i < 60 else 0.0 if i < 100 else 60.0), (28.0 if i < 130 else 0.0)
        h.push(t, w, s)
        v.command(t, w, s)
        for _ in range(4):
            v.step(0.01)
    assert h.at(6.0) == pytest.approx(-math.degrees(v.psi), abs=3.0)


# ---- wiring ----
def test_off_by_default_and_only_in_the_trial_profile():
    assert PDImageConfig().lock_guard == 0.0
    assert Pipeline(**controller_cfgs(Path(Y10B), "pd")).controller.guard is None
    a, b = (yaml.safe_load(open(p, encoding="utf-8")) for p in (Y10B, V3))
    assert b["pd"].pop("lock_guard") == 1 and a == b
    others = [p for p in Path(V3).parent.glob("*.yaml") if p.name not in (Path(V3).name, "profiles.yaml")]
    assert others and not any("lock_guard" in p.read_text(encoding="utf-8") for p in others)
    prof = yaml.safe_load(open("app/control/config/profiles.yaml", encoding="utf-8"))
    assert prof["default"] == "race_default" and prof["profiles"]["s14y10b_latch3"]["config"] == V3


def test_guard_models_the_new_car_not_the_old_one():
    p = Pipeline(**controller_cfgs(Path(V3), "pd"))
    assert p.controller.guard.heading.car == NEW_CAR and NEW_CAR.max_steer_right_deg == 22.65
    assert p.selector.history.m.max_steer_deg == 18.7          # lat_comp keeps its own model


def test_log_columns_are_in_debug_csv_only():
    assert Pipeline(**controller_cfgs(Path(V3), "pd")).debug_fields() == EDGE_DEBUG + GUARD_DEBUG
    assert Pipeline(**controller_cfgs(Path(Y10B), "pd")).debug_fields() == EDGE_DEBUG
    assert TELEMETRY_HEADER == ["time", "frame", "wheel", "speed"]


def test_pipeline_step_writes_the_guard_columns():
    p = Pipeline(**controller_cfgs(Path(V3), "pd"))
    r = p.step(np.full((360, 640, 3), 200, np.uint8), 0.0)
    assert r.track["lg_on"] == 0 and r.track["lg_turn"] == 0.0
    p.reset()
