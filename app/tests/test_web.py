"""S11: web drive session (kill, watchdogs, race bundle) and the FastAPI endpoints."""
import csv
import io
import threading
import time
import zipfile
from pathlib import Path

import numpy as np
import pytest

from app.pipeline import Pipeline
from app.web.server import build_session, create_app
from app.web.session import DriveSession, SessionConfig


class FakeCar:
    """25 fps black frames; `freeze` stops new frames (camera stalled); logs every command."""

    def __init__(self, fps: float = 25.0):
        self.fps, self.t, self.idx = fps, 0.0, -1
        self.freeze = threading.Event()
        self.cmds: list[tuple[float, float, float]] = []   # (wall, wheel, speed)

    def get_frame(self):
        if self.freeze.is_set():
            time.sleep(0.02)
            return None
        self.idx += 1
        self.t = self.idx / self.fps
        return np.zeros((180, 320, 3), np.uint8), self.t, self.idx

    def set_control(self, wheel, speed):
        self.cmds.append((time.perf_counter(), float(wheel), float(speed)))

    def stop(self):
        pass


def _wait(cond, timeout=3.0):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def fake(tmp_path):
    car = FakeCar()
    s = DriveSession(car, Pipeline(), SessionConfig(require_client=False, races_dir=tmp_path)).start()
    yield s, car
    s.close()


def test_manual_joystick_drives_and_dead_man(fake):
    s, car = fake
    assert s.manual()
    s.joystick(70, 40)
    assert _wait(lambda: car.cmds and car.cmds[-1][1:] == (70.0, 40.0))
    # no joystick message for > joy_timeout_s -> speed 0, wheel kept
    assert _wait(lambda: car.cmds[-1][1:] == (70.0, 0.0), timeout=1.5)


def test_kill_sends_zero_speed_within_200ms_and_latches(fake):
    s, car = fake
    s.manual()
    s.joystick(50, 80)
    assert _wait(lambda: car.cmds[-1][2] == 80.0)
    w0 = time.perf_counter()
    ms = s.kill()
    sent = [c for c in car.cmds if c[0] >= w0 and c[2] == 0.0]
    assert sent and (sent[0][0] - w0) * 1e3 < 200 and ms < 200      # NFR-05
    assert s.status.mode == "killed"
    s.joystick(50, 80)
    time.sleep(0.2)
    assert all(c[2] == 0.0 for c in car.cmds if c[0] >= w0)        # latched
    assert not s.manual() and not s.start_race()
    s.arm()
    assert s.status.mode == "idle" and s.manual()


def test_frame_watchdog_zero_speed_after_500ms(fake):
    s, car = fake
    s.manual()
    s.joystick(50, 60)
    assert _wait(lambda: car.cmds[-1][2] == 60.0)
    t_freeze = time.perf_counter()
    car.freeze.set()
    s.joystick(50, 60)
    assert _wait(lambda: s.status.watchdog, timeout=1.5)            # REQ-05
    z = [c for c in car.cmds if c[0] >= t_freeze and c[2] == 0.0]
    assert z and 0.45 <= z[0][0] - t_freeze <= 0.65


def test_client_watchdog_kills_when_phone_goes_silent(tmp_path):
    car = FakeCar()
    s = DriveSession(car, Pipeline(), SessionConfig(client_timeout_s=0.3, races_dir=tmp_path)).start()
    try:
        s.manual()
        s.joystick(50, 50)
        assert _wait(lambda: s.status.mode == "killed", timeout=1.5)
        assert s.status.kill_reason == "client lost" and car.cmds[-1][2] == 0.0
    finally:
        s.close()


def test_sim_race_writes_bundle(tmp_path):
    cfg = SessionConfig(race_s=1.0, require_client=False, realtime=False, races_dir=tmp_path)
    s = build_session("sim", track="oval", cfg=cfg).start()
    try:
        assert s.start_race()
        assert _wait(lambda: s.status.mode == "idle" and s.bundles(), timeout=20)
    finally:
        s.close()
    (b,) = s.bundles()
    assert {"telemetry.csv", "debug.csv", "summary.json", "original.mp4", "overlay.mp4"} <= set(b["files"])
    rows = list(csv.reader(open(tmp_path / b["id"] / "telemetry.csv", encoding="utf-8")))
    assert rows[0] == ["time", "frame", "wheel", "speed"]
    assert 20 <= len(rows) - 1 <= 30                                 # 1 s at 25 fps
    assert max(float(r[3]) for r in rows[1:]) > 0                    # the pipeline drove


def test_http_and_websocket(tmp_path):
    from fastapi.testclient import TestClient

    car = FakeCar()
    s = DriveSession(car, Pipeline(), SessionConfig(require_client=False, races_dir=tmp_path)).start()
    try:
        with TestClient(create_app(s)) as c:
            assert c.get("/").status_code == 200
            assert c.get("/api/status").json()["mode"] == "idle"
            with c.websocket_connect("/ws") as ws:
                assert "mode" in ws.receive_json()
                ws.send_json({"type": "cmd", "cmd": "manual"})
                ws.send_json({"type": "cmd", "cmd": "record"})
                ws.send_json({"type": "joy", "wheel": 30, "speed": 20})
                assert _wait(lambda: car.cmds and car.cmds[-1][1:] == (30.0, 20.0))
                time.sleep(0.3)
                ws.send_json({"type": "cmd", "cmd": "stop_record"})
                r = c.post("/api/kill").json()
                assert r["ok"] and r["kill_ms"] < 200
            assert _wait(lambda: s.bundles())
            name = s.bundles()[0]["id"]
            z = c.get(f"/api/bundle/{name}")
            assert z.status_code == 200
            assert f"{name}/telemetry.csv" in zipfile.ZipFile(io.BytesIO(z.content)).namelist()
            assert c.get("/api/bundle/..%2Fsecret").status_code == 404
            assert c.post("/api/nope").status_code == 404
    finally:
        s.close()


def test_race_lap_count_in_status(tmp_path):
    """REQ-69: laps completed since the race started, from the source's lap counter."""
    car = FakeCar()
    total = {"laps": 3}                                  # laps the source counted before the race
    cfg = SessionConfig(require_client=False, races_dir=tmp_path)
    s = DriveSession(car, Pipeline(), cfg, lap_count=lambda: total["laps"]).start()
    try:
        snap = s.snapshot()
        assert snap["lap_counting"] is True and snap["laps"] is None
        assert s.start_race()
        assert _wait(lambda: s.status.laps == 0)
        total["laps"] = 5
        assert _wait(lambda: s.snapshot()["laps"] == 2)
        total["laps"] = 0                                # source restarted (new SimCar)
        assert _wait(lambda: s.snapshot()["laps"] == 0)
    finally:
        s.close()


def test_no_lap_counting_reports_na(fake):
    """REQ-69: a source without lap counting (video, real car) -> no count, page shows N/A."""
    s, _ = fake
    assert s.start_race()
    assert _wait(lambda: s.status.race_left_s is not None)
    snap = s.snapshot()
    assert snap["lap_counting"] is False and snap["laps"] is None
    page = (Path(__file__).parents[1] / "web" / "static" / "index.html").read_text(encoding="utf-8")
    assert 'id="laps"' in page and '"N/A"' in page


def test_sim_session_counts_laps(tmp_path):
    cfg = SessionConfig(require_client=False, realtime=False, races_dir=tmp_path)
    s = build_session("sim", track="oval", cfg=cfg)
    assert s.status.lap_counting and s.lap_count() == 0


def test_race_timer_counts_down_and_stop_ends_the_race(fake):
    """REQ-68 remaining time during a race; REQ-63 Stop -> speed 0, idle, bundle closed."""
    s, car = fake
    assert s.start_race()
    assert _wait(lambda: s.status.race_left_s is not None)
    first = s.status.race_left_s
    assert 59.0 <= first <= 60.0
    assert _wait(lambda: s.status.race_left_s < first - 0.2)
    s.idle()                                              # the page's Stop
    assert s.status.mode == "idle" and car.cmds[-1][2] == 0.0
    assert _wait(lambda: s.status.race_left_s is None)
    assert _wait(lambda: s.bundles())                    # race bundle closed (summary.json written)


def test_mjpeg_stream_gets_overlay_jpegs(fake):
    """REQ-65: the output thread publishes a new JPEG of the overlay for the stream."""
    s, _ = fake
    seq, jpg = s.wait_jpeg(0, timeout=2.0)
    assert seq > 0 and jpg[:2] == b"\xff\xd8"
    seq2, _ = s.wait_jpeg(seq, timeout=2.0)
    assert seq2 > seq


def test_kill_during_race_stops_race_and_bundle(fake):
    """State machine Race -> Killed: speed 0, race timer cleared, bundle closed; arm -> Idle."""
    s, car = fake
    assert s.start_race()
    assert _wait(lambda: s.status.race_left_s is not None)
    s.kill()
    assert s.status.mode == "killed" and car.cmds[-1][2] == 0.0
    assert _wait(lambda: s.status.race_left_s is None and s.bundles())
    s.arm()
    assert s.status.mode == "idle"


def test_video_source_session(tmp_path):
    """REQ-01: the recorded-video operating mode; it has no lap counting (REQ-69 N/A)."""
    import cv2
    from app.car_interface import VideoFileCar
    p = tmp_path / "v.mp4"
    w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 25.0, (64, 36))
    for _ in range(3):
        w.write(np.zeros((36, 64, 3), np.uint8))
    w.release()
    s = build_session("video", video=p, cfg=SessionConfig(require_client=False, races_dir=tmp_path))
    assert isinstance(s.car, VideoFileCar) and not s.status.lap_counting
    with pytest.raises(ValueError):
        build_session("rc")
