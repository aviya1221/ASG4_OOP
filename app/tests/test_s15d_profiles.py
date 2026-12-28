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
    assert profs["race_default"].config.name == "tuned_real_comp_crawl_s14y2g.yaml"   # S14y2 gradient, 2026-12-09
    assert profs["s14y2"].config.name == "tuned_real_comp_crawl_s14y2.yaml"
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
def _clip(tmp_path) -> Path:
    """A 3-frame video, so these tests also run in a clone without the sample video (it is not in git)."""
    import cv2
    p = tmp_path / "clip.mp4"
    w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 25.0, (64, 36))
    for _ in range(3):
        w.write(np.zeros((36, 64, 3), np.uint8))
    w.release()
    return p


def test_profile_endpoints(tmp_path):
    profs, default = load_profiles()
    s = build_session("video", video=_clip(tmp_path),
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
    s = build_session("video", video=_clip(tmp_path), cfg=cfg, profile="race_default",
                      profiles=profs, default_profile=default)
    assert s.status.profile == "race_default" and s.pipe.det_cfg.line_hue_delta == 30
    s2 = build_session("video", video=_clip(tmp_path), cfg=cfg,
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
    # S14h: x_friend exits are report-only, however many
    assert rm.failures(a, {"micro": 7, "x_friend": 30, "laps": 40}, best, 0.02) == []
    stored = rm.merge_best(best, {"c": {rec: {"n": 1000, "tier0": 950, "hold": 70, "stop": 5}}}, {})
    assert stored[rec]["tier0"] == [950, "c"] and stored[rec]["hold"] == [50, "a"]


def test_matrix_names_and_set():
    assert rm.cand_name(Path("app/control/config/tuned_real_comp_crawl_s14y2.yaml")) == "s14y2"
    assert rm.rec_id("races/web_manual_20261207_225643") == "225643"
    ids = {rm.rec_id(r) for recs in rm.RECORDINGS.values() for r in recs}
    assert ids == {"225643", "225805", "175621", "093559", "095802", "233935", "204940", "094344", "231738"}


# ---------------- board check ----------------
from app.control.profiles import Profile                                  # noqa: E402
from app.tests.synthetic_road import MARKER, PAPER, paper_frame           # noqa: E402
from app.vision.board_check import read_board, recommend                  # noqa: E402
from app.vision.lane_detector import DetectorConfig                       # noqa: E402

BASE = DetectorConfig.from_yaml()


def _bgr(h, s, v):
    import cv2
    return tuple(int(x) for x in cv2.cvtColor(np.uint8([[[h, s, v]]]), cv2.COLOR_HSV2BGR)[0, 0])


def _board(paper=None, ink=None):
    img, _ = paper_frame(BASE, centre_shift=0.2)
    p, m = np.all(img == PAPER, axis=2), np.all(img == MARKER, axis=2)
    if paper is not None:
        img[p] = paper
    if ink is not None:
        img[m] = ink
    return img


@pytest.mark.parametrize("paper,ink,want", [
    (None, None, ("white", "black")),
    (_bgr(172, 56, 250), None, ("pink", "black")),
    (_bgr(5, 61, 250), None, ("pink", "black")),                        # salmon
    (None, _bgr(110, 160, 200), ("white", "blue")),
    (_bgr(172, 56, 250), _bgr(110, 150, 200), ("pink", "blue")),
    (None, _bgr(60, 180, 150), ("white", "green")),
])
def test_board_reading_paper_and_ink(paper, ink, want):
    r = read_board([_board(paper, ink)] * 10)
    assert (r.paper, r.ink) == want and r.contrast > 1.0 and r.ink_share > 0.005
    profs, default = load_profiles()
    assert recommend(r, profs, default).profile == "race_default" and not r.warnings


def test_faint_pink_cast_is_white_with_a_warning():
    r = read_board([_board(_bgr(172, 24, 250))] * 5)
    assert r.paper == "white" and any("faint pink" in w for w in r.warnings)


def test_recommend_first_matching_profile_default_first():
    r = read_board([_board(None, _bgr(110, 160, 200))] * 3)            # white / blue
    p = lambda n, paper, ink: Profile(n, INDEX, extra={"match": {"paper": paper, "ink": ink}})
    profs = {"black_only": p("black_only", ["white"], ["black"]), "blue": p("blue", ["white"], ["blue"]),
             "any": p("any", ["any"], ["any"])}
    assert recommend(r, profs, "black_only").profile == "blue"
    assert recommend(r, profs, "any").profile == "any"
    r2 = read_board([_board(None, _bgr(110, 160, 200))] * 3)
    r2 = recommend(r2, {"black_only": profs["black_only"]}, "black_only")
    assert r2.profile == "black_only" and any("no profile lists" in w for w in r2.warnings)


def test_board_check_warns_on_floor_no_ink_and_motion():
    from app.tests.synthetic_road import WOOD
    floor = np.full((BASE.proc_h, BASE.proc_w, 3), WOOD, np.uint8)
    r = read_board([floor] * 5)
    assert r.paper == "warm" and any("little ink" in w for w in r.warnings) and any("warm" in w for w in r.warnings)
    moving = [_board(), np.roll(_board(), 40, axis=1)] * 3
    assert any("stand still" in w for w in read_board(moving).warnings)


def test_session_board_check_recommends_without_switching(tmp_path):
    s, made = _session(tmp_path)
    s.car.get_frame = lambda: (time.sleep(0.01), (_board(), time.perf_counter(), int(time.perf_counter() * 100)))[1]
    s.start()
    try:
        r = s.board_check(0.5)
        assert r["ok"] and r["paper"] == "white" and r["ink"] == "black" and r["profile"] == "race_default"
        assert s.status.profile == "s14o2" and len(made) == 1 and s._bc is None
        s.start_race()
        assert not s.board_check(0.2)["ok"]
    finally:
        s.close()
