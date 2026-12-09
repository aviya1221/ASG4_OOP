"""S15d: config profiles (index, web picker = fresh pipeline, no state carried over) + regression matrix helpers."""
import csv
import json
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.control.profiles import INDEX, load_profiles
from app.pipeline import Pipeline
from app.tools import regress_matrix as rm
from app.web.server import build_session, controller_cfgs, create_app
from app.web.session import DriveSession, SessionConfig


class FakeCar:
    def __init__(self):
        self.idx = -1

    def get_frame(self):
        self.idx += 1
        time.sleep(0.005)
        return np.full((180, 320, 3), 200, np.uint8), self.idx / 25.0, self.idx

    def set_control(self, wheel, speed):
        pass

    def stop(self):
        pass


def _wait(cond, timeout=3.0):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


# ---------------- profile index ----------------
def test_index_loads_and_every_config_exists():
    profs, default = load_profiles()
    assert default == "race_default" and default in profs
    assert profs["race_default"].config.name == "tuned_real_comp_crawl_s14y2.yaml"
    assert profs["s14o2"].config.name == "tuned_real_comp_crawl_s14o2.yaml"
    for p in profs.values():
        assert p.config.exists() and p.chosen and p.numbers and p.boards
        controller_cfgs(p.config, "pd")                 # every profile builds


def test_index_missing_config_is_an_error(tmp_path):
    f = tmp_path / "p.yaml"
    f.write_text("default: a\nprofiles:\n  a: {config: no/such.yaml}\n")
    with pytest.raises(FileNotFoundError):
        load_profiles(f)


# ---------------- session switch ----------------
def _session(tmp_path, profs=None):
    profs = profs or load_profiles()[0]
    made = []

    def make(name):
        p = Pipeline(**controller_cfgs(profs[name].config, "pd"))
        made.append((name, p))
        return p
    s = DriveSession(FakeCar(), make("s14o2"), SessionConfig(require_client=False, races_dir=tmp_path),
                     make_pipe=make, profile="s14o2", profile_config=profs["s14o2"].config.as_posix())
    s.profiles = profs
    return s, made


def test_switch_installs_a_fresh_pipeline_no_state_carried(tmp_path):
    s, made = _session(tmp_path)
    s.start()
    try:
        old = s.pipe
        assert s.start_race() and _wait(lambda: old.detector._last_polarity is not None or s.status.frame > 20)
        s.idle()
        ok, _ = s.set_profile("race_default", "x.yaml")
        assert ok and s.status.profile == "race_default"
        assert _wait(lambda: s.pipe is not old)
        new = made[-1][1]
        assert s.pipe is new and new.det_cfg.line_hue_delta == 30 and old.det_cfg.line_hue_delta == 0
        # every stateful part is a new object (paper_guard state lives in the detector)
        for part in ("detector", "filter", "edge_track", "controller", "selector"):
            assert getattr(new, part) is not getattr(old, part)
        assert new.detector.guard_drops == 0
    finally:
        s.close()


def test_switch_refused_while_racing_recording_or_killed(tmp_path):
    s, made = _session(tmp_path)
    s.start()
    try:
        s.start_race()
        ok, why = s.set_profile("race_default")
        assert not ok and "racing" in why and s.status.profile == "s14o2"
        s.idle()
        s.start_recording()
        ok, why = s.set_profile("race_default")
        assert not ok and "recording" in why
        s.stop_recording()
        s.kill()
        assert not s.set_profile("race_default")[0]
        s.arm()
        assert s.set_profile("race_default")[0]
        assert len(made) == 2                         # refused requests built nothing
    finally:
        s.close()


def test_recording_meta_names_the_profile(tmp_path):
    s, _ = _session(tmp_path)
    s.start()
    try:
        assert s.set_profile("race_default", "cfg/race.yaml")[0]
        name = s.start_recording()
        assert _wait(lambda: s.status.frame > 5)
        time.sleep(0.2)
        s.stop_recording()
        meta = tmp_path / name / "summary.json"
        assert _wait(meta.exists)
        m = json.loads(meta.read_text())
        assert m["profile"] == "race_default" and m["config"] == "cfg/race.yaml"
    finally:
        s.close()


# ---------------- web endpoints ----------------
def test_profile_endpoints(tmp_path):
    profs, default = load_profiles()
    s = build_session("video", video=Path("data/raw/sample_fpv.mp4"),
                      cfg=SessionConfig(require_client=False, races_dir=tmp_path),
                      config=profs["s14o2"].config, profiles=profs, default_profile=default)
    assert s.status.profile == "s14o2"                # --config matching a profile is shown by its name
    c = TestClient(create_app(s))
    d = c.get("/api/profiles").json()
    assert d["current"] == "s14o2" and d["default"] == "race_default"
    assert {p["name"] for p in d["profiles"]} >= {"race_default", "s14o2"}
    r = c.post("/api/profile/race_default").json()
    assert r["ok"] and r["profile"] == "race_default" and c.get("/api/status").json()["profile"] == "race_default"
    assert c.post("/api/profile/nope").status_code == 404


def test_start_on_profile_and_plain_config(tmp_path):
    profs, default = load_profiles()
    cfg = SessionConfig(require_client=False, races_dir=tmp_path)
    s = build_session("video", video=Path("data/raw/sample_fpv.mp4"), cfg=cfg, profile="race_default",
                      profiles=profs, default_profile=default)
    assert s.status.profile == "race_default" and s.pipe.det_cfg.line_hue_delta == 30
    s2 = build_session("video", video=Path("data/raw/sample_fpv.mp4"), cfg=cfg,
                       config=Path("app/control/config/tuned_real_comp_crawl_s14z.yaml"))
    assert s2.status.profile == "file:tuned_real_comp_crawl_s14z" and s2.make_pipe is None
    assert not s2.set_profile("race_default")[0]


# ---------------- regression matrix ----------------
def _replay_csv(p: Path, modes: str, tiers: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["frame", "tier", "mode"])
        for i, (m, t) in enumerate(zip(modes, tiers)):
            w.writerow([i, t, {"p": "pass", "h": "hold", "s": "stop"}[m]])


def test_matrix_counts(tmp_path):
    _replay_csv(tmp_path / "r.csv", "pp" + "h" * 13 + "pshh", "00" + "3" * 13 + "0333")
    c = rm.counts(tmp_path / "r.csv")
    assert c == {"n": 19, "tier0": 3, "hold": 15, "stop": 1, "holds12": 1, "longest": 13}


def test_matrix_best_and_tolerance():
    rec = "races/web_x_111"
    a = {rec: {"n": 1000, "tier0": 900, "hold": 50, "stop": 10}}
    b = {rec: {"n": 1000, "tier0": 870, "hold": 60, "stop": 40}}
    best = rm.merge_best({}, {"a": a, "b": b}, {"a": {"micro": 7, "x_friend": 3, "laps": 40},
                                               "b": {"micro": 8, "x_friend": 4, "laps": 41}})
    assert best[rec]["tier0"] == [900, "a"] and best[rec]["stop"] == [10, "a"]
    assert best["sim"]["micro"] == [7, "a"] and best["sim"]["laps"] == [41, "b"]
    assert rm.failures(a, {"micro": 7, "x_friend": 3, "laps": 40}, best, 0.02) == []
    why = rm.failures(b, {"micro": 8, "x_friend": 4, "laps": 41}, best, 0.02)
    # tier0 -30 > 20 slack, stop +30 > 20, micro +1 > 0; hold +10 and x_friend +1 are within tolerance
    assert len(why) == 3 and any("tier0" in w for w in why) and any("stop" in w for w in why) \
        and any("micro" in w for w in why)
    stored = rm.merge_best(best, {"c": {rec: {"n": 1000, "tier0": 950, "hold": 70, "stop": 5}}}, {})
    assert stored[rec]["tier0"] == [950, "c"] and stored[rec]["hold"] == [50, "a"]


def test_matrix_names_and_set():
    assert rm.cand_name(Path("app/control/config/tuned_real_comp_crawl_s14y2.yaml")) == "s14y2"
    assert rm.rec_id("races/web_manual_20261207_225643") == "225643"
    ids = {rm.rec_id(r) for recs in rm.RECORDINGS.values() for r in recs}
    assert ids == {"225643", "225805", "175621", "093559", "095802", "233935", "204940", "094344", "231738"}
