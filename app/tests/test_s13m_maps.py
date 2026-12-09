"""S13m: track map format + library, lap tracker, command localiser, mini-map overlay, web session wiring."""
from __future__ import annotations

import csv
import math
import time

import numpy as np
import pytest

from app.maps.progress import CommandLocaliser, LapTracker, MapProgress
from app.maps.track_map import MAPS_DIR, TrackMap, list_maps
from app.sim import track_gen
from app.sim.vehicle import CAR_BOARD_YAML, CarParams


def _circle_map(r=0.4, w=0.05) -> TrackMap:
    a = np.linspace(0, 2 * np.pi, 400, endpoint=False)
    return TrackMap.from_points("circle", np.column_stack([r * np.cos(a), r * np.sin(a)]), w, source="test")


def test_map_roundtrip_and_library(tmp_path):
    m = _circle_map()
    assert m.length == pytest.approx(2 * np.pi * 0.4, rel=0.01)
    r, _ = m.tightest()
    assert r == pytest.approx(0.4, rel=0.02)
    y, png = m.save(tmp_path)
    assert png.exists() and png.stat().st_size > 0
    m2 = TrackMap.load("circle", tmp_path)
    assert np.allclose(m2.xy, m.xy, atol=1e-4) and np.allclose(m2.half_w, 0.05)
    (tmp_path / "junk.yaml").write_text("not: a map\n", encoding="utf-8")
    lib = list_maps(tmp_path)
    assert [e["name"] for e in lib] == ["circle"] and lib[0]["road_width_m"] == pytest.approx(0.10)
    _, s, lat = m.project([0.45, 0.0])
    assert s == pytest.approx(0.0, abs=0.02) or s == pytest.approx(m.length, abs=0.02)
    assert lat == pytest.approx(0.05, abs=0.005)          # counter-clockwise: outside is the right


def test_home_board_map_in_library():
    """tracks/x_home: the home board from its photo trace (S14r), 70 x 100 cm, road ~10 cm (S13b)."""
    m = TrackMap.load("x_home")
    assert m.length == pytest.approx(track_gen.get_track("x_home").length, abs=0.02)
    x0, y0, x1, y1 = m.bounds
    assert (x1 - x0 - 2 * m.margin_m) < 0.75 and (y1 - y0 - 2 * m.margin_m) < 1.05
    assert 0.09 <= float(np.median(2 * m.half_w)) <= 0.11
    names = {e["name"] for e in list_maps(MAPS_DIR)}
    assert {"x_home", "x_friend", "m_oval"} <= names


def test_lap_tracker_laps_void_and_backwards():
    lt = LapTracker(2.0)
    t = 0.0
    for s in np.arange(0, 4.2, 0.05):                       # two clean laps
        st = lt.update(t, s)
        t += 0.1
    assert st.laps == 2 and st.laps_valid == 2 and st.best_lap_s == pytest.approx(4.0, abs=0.11)
    st = lt.update(t, 0.3, exited=True)                     # exit in lap 3: voided, last valid s kept
    assert st.void and st.exits == 1 and st.last_valid_s == pytest.approx(0.2, abs=0.06)
    for s in np.arange(0.3, 2.12, 0.05):
        t += 0.05
        st = lt.update(t, s)
    assert st.laps == 3 and st.laps_valid == 2 and st.last_void and st.best_lap_s == pytest.approx(4.0, abs=0.11)
    for s in np.arange(0.0, -0.6, -0.05):                   # backwards over the start line: no lap
        st = lt.update(t, s)
    assert st.laps == 3
    lt2 = LapTracker(2.0)
    assert lt2.update(0.0, 1.95).laps == 0                  # placed just behind the line
    assert lt2.update(0.1, 0.05).laps == 0                  # crossing it is the start, not a lap


def _wheel_for(car: CarParams, kappa: float) -> float:
    delta = math.atan(-kappa * car.wheelbase_m)             # + = right; map kappa + = left
    d = math.degrees(abs(delta))
    full = (car.max_steer_right_deg if delta > 0 else car.max_steer_left_deg) or car.max_steer_deg
    mag = min(d / full, 1.0)
    dz = car.steer_deadzone
    return 50.0 + math.copysign(dz + mag * (50.0 - dz), delta) if mag > 0 else 50.0


def test_command_localiser_fixes_speed_error():
    """The car is 15 % faster than the model: dead reckoning drifts, the map match keeps s within ~10 cm."""
    m = TrackMap.load("x_home")
    car = CarParams.from_yaml(CAR_BOARD_YAML)
    loc = CommandLocaliser(m, car, turn_lag_m=0.0)
    dr = CommandLocaliser(m, car, turn_lag_m=0.0, min_gain=2.0)
    ks = m.kappa_smooth(0.10)
    speed = 25.0
    v_true = 1.15 * car.speed_mps(speed)
    dt, t, s_true = 0.04, 0.0, 0.0
    errs, errs_dr = [], []
    while s_true < 2 * m.length:
        v_now = v_true if t >= car.latency_s + 0.5 else 0.0
        s_cmd = s_true + v_true * car.latency_s            # the command is applied latency_s later
        w = _wheel_for(car, float(ks[int(round(s_cmd / track_gen.DS)) % m.n]))
        e = (loc.update(t, w, speed) - s_true + m.length / 2) % m.length - m.length / 2
        e_dr = (dr.update(t, w, speed) - s_true + m.length / 2) % m.length - m.length / 2
        errs.append(abs(e))
        errs_dr.append(abs(e_dr))
        t += dt
        s_true += v_now * dt
    assert errs[-1] < 0.12 and max(errs[len(errs) // 2:]) < 0.15     # 15 % drift on a straight until the next bend
    assert errs_dr[-1] > 0.4                                # 15 % of two laps (~0.9 m) less the start
    assert loc.fixes > 0


def test_overlay_minimap_draws():
    from app.maps.progress import LapState
    from app.telemetry.overlay import draw_overlay
    m = TrackMap.load("x_home")
    f = np.zeros((360, 640, 3), np.uint8)
    hud = LapState(laps=1, s_m=1.0, progress=0.32, lap_t=3.0, last_lap_s=15.2).hud()
    out = draw_overlay(f, None, 50, 0, (640, 360), 180, info={"lines": [], "map": {"map": m, "s": 1.0, "lap": hud}})
    corner = out[150:, 500:]
    assert corner.any()                                     # bottom-right: the mini-map
    assert not draw_overlay(f, None, 50, 0, (640, 360), 180, info={"lines": []})[200:300, 560:620].any()


def test_web_session_sim_map(tmp_path):
    from app.web.server import build_session
    from app.web.session import SessionConfig
    cfg = SessionConfig(require_client=False, realtime=False, races_dir=tmp_path)
    s = build_session("sim", track="x_home", cfg=cfg, track_map="x_home").start()
    try:
        assert s.start_race()
        w0 = time.time()
        while time.time() - w0 < 20 and (s.status.map is None or s.status.map["s_m"] < 0.2):
            time.sleep(0.1)
        st = s.snapshot()["map"]
        assert st["name"] == "x_home" and st["src"] == "truth" and st["lap"] >= 1
        assert 0.0 <= st["progress_pct"] <= 100.0
        s.idle()
    finally:
        s.close()
    d = next(p for p in tmp_path.iterdir() if p.is_dir())
    with open(d / "debug.csv", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert {"lap", "s_m", "progress"} <= set(rows[0])
    assert float(rows[-1]["s_m"]) > 0.0
    with open(d / "telemetry.csv", newline="") as fh:   # the graded header is unchanged
        assert "s_m" not in fh.readline()


def test_map_progress_for_commands_resets():
    m = TrackMap.load("m_oval")
    p = MapProgress.for_commands(m, CarParams.from_yaml(CAR_BOARD_YAML))
    for i in range(50):
        p.step(i * 0.04, 50.0, 30.0)
    assert p.s > 0.05
    p.reset()
    r = p.step(10.0, 50.0, 0.0)
    assert r["s"] == pytest.approx(0.0) and r["lap"]["lap"] == 1 and r["src"] == "est"
