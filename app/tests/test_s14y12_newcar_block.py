"""S14y12 new-car block: the sequence, the start ramp, the stop key, and the offline report on its bundles."""
from __future__ import annotations

import json
import time

import pytest

from app.tests.test_s14y6_pink_block import Car, FakeUI
from app.tools import newcar_block as N
from app.tools import newcar_report as R


def _run(car, tmp_path, ui=None, **kw):
    b = N.NewCarBlock(car, ui or FakeUI(), tmp_path, straight_s=0.5, circle_s=1.0, **kw)
    return b.run(still_s=1.0, lead=0.2)


@pytest.fixture(scope="module")
def full(tmp_path_factory):
    """One full run (~45 s of real time: still tests, stops), shared by the tests that only read it."""
    car, d = Car(), tmp_path_factory.mktemp("full")
    return car, _run(car, d), d


def test_full_sequence_drives_every_stage_and_ends_neutral(full):
    car, m, _ = full
    names = [s["stage"] for s in m["stages"]]
    assert names == ["board", "start", "straight18", "straight22", "straight26", "left16", "right16", "left22", "right22"]
    assert all(s["result"] in ("done", "moved") for s in m["stages"])
    assert m["start_onset"] == 10                       # the fake car moves on any command > 0
    driven = {(w, s) for _, w, s in car.cmds if s > 0}
    assert {(50.0, 18.0), (50.0, 22.0), (50.0, 26.0), (0.0, 16.0), (100.0, 16.0), (0.0, 22.0), (100.0, 22.0)} <= driven
    assert max(s for _, _, s in car.cmds) <= N.MAX_SPEED
    assert car.cmds[-1][1:] == (50.0, 0.0)


def test_start_ramp_stops_the_car_at_the_onset(full):
    car, m, _ = full
    ramp = [c for c in car.cmds if c[1] == 50.0 and c[2] > 0 and c[2] < 18.0]
    assert {s for _, _, s in ramp} == {10.0}            # moved at once: no higher step was sent
    assert m["stages"][1]["onset"] == 10


def test_stop_key_in_a_straight_ends_the_block(tmp_path):
    car = Car()
    def pressed():                                      # Space 0.2 s into the 18 % straight
        t18 = next((t for t, _, s in car.cmds if s == 18.0), None)
        return t18 is not None and time.perf_counter() - t18 > 0.2
    ui = FakeUI(pressed)
    m = _run(car, tmp_path, ui)
    assert m["aborted"]
    assert not any(s >= 22.0 for _, _, s in car.cmds)
    assert car.cmds[-1][1:] == (50.0, 0.0)


def test_speed_above_the_limit_is_refused(tmp_path):
    with pytest.raises(ValueError):
        N.NewCarBlock(Car(), FakeUI(), tmp_path, straights=(30.0,))


def test_report_reads_the_bundles(full):
    tmp_path = full[2]
    (tmp_path / "block.json").write_text(json.dumps({"car": "x", "start_onset": 10}), encoding="utf-8")
    assert R.main([str(tmp_path), "--old-circles", str(tmp_path / "none"), "--old-board", str(tmp_path / "none")]) == 0
    rep = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert rep["start_onset"] == 10 and "straight18" in rep and "left16" in rep


def test_block2_drives_three_middles_and_both_locks_and_fits_the_trim(tmp_path):
    car = Car()
    b = N.NewCarBlock(car, FakeUI(), tmp_path, circle_s=1.0, trim_s=1.5)
    m = b.run(lead=0.2, stages=N.BLOCK2)
    assert [s["stage"] for s in m["stages"]] == ["trim0", "trim5", "trim10", "left22", "right22"]
    wheels = [s["wheel"] for s in m["stages"][:3]]
    assert wheels[0] == 50.0 and wheels[0] > wheels[1] > wheels[2] > 40.0          # - = left of the middle
    from app.real.config import RealCarConfig
    mp = RealCarConfig.from_yaml().mapping
    assert [mp.ch1(w) - mp.ch1(50.0) for w in wheels] == [0, -5, -10]
    assert all("clock" in s for s in m["stages"]) and car.cmds[-1][1:] == (50.0, 0.0)


def test_report_finds_the_trim_that_drives_straight(tmp_path, monkeypatch):
    drifts = {"trim0": 5.0, "trim5": 1.0, "trim10": -3.0}
    for n in drifts:
        (tmp_path / n).mkdir()
    monkeypatch.setattr(R, "drift", lambda d: {"frames": 50, "drift_deg_s": drifts[d.name]})
    stages = [{"stage": f"trim{-u}", "trim": u} for u in N.TRIMS]
    (tmp_path / "block.json").write_text(json.dumps({"stages": stages}), encoding="utf-8")
    none = str(tmp_path / "none")
    assert R.main([str(tmp_path), "--old-circles", none, "--old-board", none]) == 0
    fit = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))["trim_fit"]
    assert fit == {"deg_s_per_unit": 0.8, "steer_trim": -6.2}


def test_block3_drives_the_larger_trims_and_then_the_lap(tmp_path, monkeypatch):
    car, laps = Car(), []
    b = N.NewCarBlock(car, FakeUI(), tmp_path, trim_s=0.5, trims=(-12, -16, -20), laps=[("a", 1), ("b", 2)])
    monkeypatch.setattr(b, "lap", lambda s, name: laps.append((s, name, b.pipe)))
    m = b.run(lead=0.2, stages=("trim", "lap"), lap_s=7.0)
    assert [s["trim"] for s in m["stages"]] == [-12, -16, -20] and laps == [(7.0, "lap_a", 1), (7.0, "lap_b", 2)]
    from app.real.config import RealCarConfig
    mp = RealCarConfig.from_yaml().mapping
    assert [mp.ch1(s["wheel"]) - mp.ch1(50.0) for s in m["stages"]] == [-12, -16, -20]


def test_each_car_gets_its_own_mapping_by_its_wifi_name(monkeypatch, tmp_path):
    from app.real import config as C
    common = C.RealCarConfig.from_yaml(car="WL_FPV_CAR_98944436").mapping
    assert (common.steer_trim, common.steer_right_sat, common.steer_left_sat) == (0, 96, 127)      # the borrowed car: unchanged
    monkeypatch.setattr(C, "connected_ssid", lambda: "WL_FPV_CAR_99477506")
    cfg = C.RealCarConfig.from_yaml()
    assert cfg.car == "WL_FPV_CAR_99477506"
    m = cfg.mapping
    # 2026-12-24: the new car's trim is -11 (FINDINGS "Trim -11 for the new car"); full locks on CH1 1 / 224, where its turning circles were measured
    assert m.ch1(50.0) == 117
    assert (m.ch1(0.0), m.ch1(100.0)) == (1, 224)
    assert [m.ch2(v) for v in range(0, 101)] == [common.ch2(v) for v in range(0, 101)]
    monkeypatch.setattr(C, "connected_ssid", lambda: "Home")
    assert C.RealCarConfig.from_yaml().mapping == common
    # the mechanism: a `cars:` entry goes on top of `mapping:` only on its own network
    p = tmp_path / "c.yaml"
    p.write_text("mapping: {steer_trim: 0}\ncars:\n  X:\n    steer_trim: -11\n    steer_left_sat: 116\n", encoding="utf-8")
    x, home = C.RealCarConfig.from_yaml(p, car="X").mapping, C.RealCarConfig.from_yaml(p, car="Y").mapping
    assert (x.ch1(50.0), x.ch1(0.0)) == (117, 1) and (home.ch1(50.0), home.ch1(0.0)) == (128, 64)


def test_a_typo_in_a_cars_entry_fails_on_every_network(tmp_path):
    from app.real.config import RealCarConfig
    p = tmp_path / "c.yaml"
    p.write_text("mapping: {}\ncars:\n  X:\n    steer_trimm: 3\n", encoding="utf-8")
    with pytest.raises(ValueError, match="steer_trimm"):
        RealCarConfig.from_yaml(p, car="Y")
