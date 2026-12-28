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


def test_record_and_race_keep_the_chosen_profile(tmp_path):
    """S15e: Record, a race (pipeline reset) and the bundle meta all stay on the start profile; meta has the
    config path + hash (S14h block 1 bundles said race_default: nothing may swap the pipeline back)."""
    from app.control.profiles import load_profiles
    from app.web.session import config_hash
    profs, default = load_profiles()
    assert default != "s14g5" and profs["s14g5"].config != profs[default].config
    cfg = SessionConfig(race_s=0.5, require_client=False, realtime=False, races_dir=tmp_path)
    s = build_session("sim", track="oval", cfg=cfg, profile="s14g5", profiles=profs, default_profile=default).start()
    try:
        pipe = s.pipe
        assert s.status.profile == "s14g5" and pipe.det_cfg.board_edge      # s14g5 = board_edge on
        name = s.start_recording()
        assert _wait(lambda: s._rec is not None)
        s.stop_recording()
        assert _wait(lambda: (tmp_path / name / "summary.json").exists())
        assert s.start_race()
        assert _wait(lambda: s.status.mode == "idle" and len(s.bundles()) == 2, timeout=20)
        assert s.pipe is pipe and s.status.profile == "s14g5"                # reset, never rebuilt / swapped
    finally:
        s.close()
    import json
    for b in s.bundles():
        meta = json.loads((tmp_path / b["id"] / "summary.json").read_text())
        assert meta["profile"] == "s14g5"
        assert Path(meta["config"]).name == profs["s14g5"].config.name
        assert meta["config_sha256"] == config_hash(profs["s14g5"].config.as_posix()) and len(meta["config_sha256"]) == 16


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


def test_race_speed_follows_the_page_cap(tmp_path):
    """S13r: the page's speed cap (keys 1-0) also caps the pipeline's race speed, live."""
    cfg = SessionConfig(require_client=False, realtime=False, races_dir=tmp_path)
    s = build_session("sim", track="oval", cfg=cfg).start()
    try:
        assert s.start_race()
        assert _wait(lambda: s.status.speed > 15.0, timeout=10.0)
        s.set_race_cap(10.0)
        time.sleep(0.3)
        seen = []
        assert not _wait(lambda: seen.append(s.status.speed) or seen[-1] > 10.0, timeout=1.0)
        s.set_race_cap(float("nan"))                     # ignored: the cap stays 10
        assert s._race_cap == 10.0
    finally:
        s.close()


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


# ---------------- hardening pass: race-day failure modes ----------------

def _drive_threads():
    return [t for t in threading.enumerate() if t.name.startswith("drive-") and t.is_alive()]


def test_race_survives_silent_phone_by_default(tmp_path):
    """A race is autonomous (SRS: no human in the loop): a sleeping phone only flags the link."""
    car = FakeCar()
    s = DriveSession(car, Pipeline(), SessionConfig(client_timeout_s=0.3, races_dir=tmp_path)).start()
    try:
        assert s.start_race()
        assert _wait(lambda: s.status.client_ok is False, timeout=1.5)
        time.sleep(0.3)
        assert s.status.mode == "race" and s.status.kill_reason is None
        assert s.snapshot()["client_ok"] is False
        s.heartbeat()
        assert _wait(lambda: s.status.client_ok)
    finally:
        s.close()


def test_race_client_kill_is_opt_in(tmp_path):
    car = FakeCar()
    cfg = SessionConfig(client_timeout_s=0.3, race_client_kill=True, races_dir=tmp_path)
    s = DriveSession(car, Pipeline(), cfg).start()
    try:
        assert s.start_race()
        assert _wait(lambda: s.status.mode == "killed", timeout=1.5)
        assert s.status.kill_reason == "client lost" and car.cmds[-1][2] == 0.0
    finally:
        s.close()


def test_joystick_rejects_non_finite_values(fake):
    s, car = fake
    s.manual()
    s.joystick(60, 30)
    s.joystick(float("nan"), 90)
    s.joystick(50, float("inf"))
    assert s._joy == (60.0, 30.0)
    assert _wait(lambda: car.cmds[-1][1:] == (60.0, 30.0))
    assert all(np.isfinite(c[1]) and np.isfinite(c[2]) for c in car.cmds)


def test_websocket_ignores_malformed_messages(tmp_path):
    from fastapi.testclient import TestClient

    car = FakeCar()
    s = DriveSession(car, Pipeline(), SessionConfig(require_client=False, races_dir=tmp_path)).start()
    try:
        with TestClient(create_app(s)) as c, c.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.send_json({"type": "cmd", "cmd": "manual"})
            for bad in ("not json", "[1, 2]", "", '{"type": "joy", "wheel": "abc", "speed": 50}',
                        '{"type": "joy", "wheel": NaN, "speed": 50}', '{"type": "cmd", "cmd": "rm -rf"}'):
                ws.send_text(bad)
            ws.send_bytes(b"\x00\xff")
            ws.send_json({"type": "joy", "wheel": 20, "speed": 35})      # the link still works
            assert _wait(lambda: car.cmds and car.cmds[-1][1:] == (20.0, 35.0))
        assert s.status.mode == "manual" and s.alive
        assert all(np.isfinite(cm[1]) and np.isfinite(cm[2]) for cm in car.cmds)
    finally:
        s.close()


def test_websocket_reconnect_storm_mid_race(tmp_path):
    """30 connect / disconnect cycles during a race: the race keeps running, nothing leaks."""
    from fastapi.testclient import TestClient

    car = FakeCar()
    s = DriveSession(car, Pipeline(), SessionConfig(client_timeout_s=0.5, races_dir=tmp_path)).start()
    try:
        with TestClient(create_app(s)) as c:
            assert c.post("/api/race").json()["ok"]
            for _ in range(30):
                with c.websocket_connect("/ws") as ws:
                    ws.send_json({"type": "ping"})
                    assert "mode" in ws.receive_json()
            assert s.status.mode == "race" and s.status.client_ok and s.alive
            assert len(_drive_threads()) == 3
            assert c.post("/api/idle").json()["ok"]
        assert _wait(lambda: s.bundles())
    finally:
        s.close()


def test_rapid_command_storm_from_many_threads(tmp_path):
    """Start / Stop / Kill / Arm / Manual / Record hammered from 4 threads: no thread dies, kill
    still latches at 0 %, every bundle that was opened is closed, no two bundles share a name."""
    car = FakeCar()
    s = DriveSession(car, Pipeline(), SessionConfig(require_client=False, races_dir=tmp_path)).start()
    cmds = [s.start_race, s.idle, s.kill, s.arm, s.manual, s.start_recording, s.stop_recording,
            lambda: s.joystick(70, 50)]
    rng_seeds = range(4)

    def hammer(seed):
        r = np.random.default_rng(seed)
        for _ in range(150):
            cmds[r.integers(len(cmds))]()
            time.sleep(float(r.uniform(0, 0.004)))

    try:
        ths = [threading.Thread(target=hammer, args=(k,)) for k in rng_seeds]
        for th in ths:
            th.start()
        for th in ths:
            th.join()
        assert s.alive
        w0 = time.perf_counter()
        s.kill()
        time.sleep(0.2)
        assert all(c[2] == 0.0 for c in car.cmds if c[0] >= w0)
    finally:
        s.close()
    dirs = [d for d in tmp_path.iterdir() if d.is_dir()]
    assert dirs and all((d / "summary.json").exists() for d in dirs)          # all closed
    assert len({d.name for d in dirs}) == len(dirs)


class FlakyCar(FakeCar):
    """Every 5th read fails to decode, every 7th is an empty image, every 11th is float data."""

    def get_frame(self):
        f = super().get_frame()
        if self.idx % 5 == 1:
            raise RuntimeError("decode error")
        if self.idx % 7 == 1:
            return np.zeros((0, 0, 3), np.uint8), f[1], f[2]
        if self.idx % 11 == 1:
            return f[0].astype(np.float32), f[1], f[2]
        return f


def test_corrupt_frames_and_source_errors_do_not_stop_the_loop(tmp_path):
    car = FlakyCar()
    s = DriveSession(car, Pipeline(), SessionConfig(require_client=False, races_dir=tmp_path)).start()
    try:
        s.manual()
        end = time.perf_counter() + 1.0
        while time.perf_counter() < end:
            s.joystick(55, 40)
            time.sleep(0.05)
        assert s.alive and s.status.errors >= 5
        assert sum(c[2] == 40.0 for c in car.cmds) > 5                  # good frames still drive
        seq, jpg = s.wait_jpeg(0, timeout=2.0)
        assert jpg is not None
    finally:
        s.close()


class FailingPipeline(Pipeline):
    """Raises on every other step; records which thread resets it."""

    def __init__(self):
        super().__init__()
        self.n, self.reset_threads = 0, []

    def step(self, frame, t):
        self.n += 1
        if self.n % 2 == 0:
            raise FloatingPointError("bad fit")
        return super().step(frame, t)

    def reset(self):
        self.reset_threads.append(threading.current_thread().name)
        super().reset()


def test_pipeline_error_sends_zero_and_race_goes_on(tmp_path):
    car, pipe = FakeCar(), FailingPipeline()
    s = DriveSession(car, pipe, SessionConfig(require_client=False, races_dir=tmp_path)).start()
    try:
        assert s.start_race()
        assert _wait(lambda: pipe.n >= 10)
        assert s.status.mode == "race" and s.alive and s.status.errors >= 4
        assert "bad fit" in s.status.message or s.status.errors
        assert set(pipe.reset_threads) == {"drive-control"}    # never reset mid-step from another thread
    finally:
        s.close()


def test_back_to_back_sessions_shut_down_cleanly(tmp_path):
    base = len(_drive_threads())
    for k in range(3):
        car = FakeCar()
        s = DriveSession(car, Pipeline(), SessionConfig(require_client=False, races_dir=tmp_path / str(k))).start()
        assert s.start_race()
        assert _wait(lambda: s.status.race_left_s is not None)
        s.close()
        s.close()                                           # idempotent
        assert not s.alive and len(_drive_threads()) == base
        assert car.cmds[-1][2] == 0.0
        (b,) = s.bundles()
        assert b["id"].startswith("web_race_")


def test_enqueue_never_blocks_or_raises_when_output_stalls(tmp_path):
    from app.web.session import _Out
    s = DriveSession(FakeCar(), Pipeline(), SessionConfig(races_dir=tmp_path))    # not started: no consumer
    while not s._out_q.full():
        s._out_q.put_nowait(None)
    w0 = time.perf_counter()
    s._enqueue(_Out(np.zeros((4, 4, 3), np.uint8), 0, 0, 50, 0, "idle", None, None, 0, 0))   # stream frame
    s._enqueue(_Out(np.zeros((4, 4, 3), np.uint8), 0, 0, 50, 0, "race", None, object(), 0, 0))
    assert time.perf_counter() - w0 < 1.0 and s.status.errors == 1


def test_bundle_names_unique_within_one_second(tmp_path):
    s = DriveSession(FakeCar(), Pipeline(), SessionConfig(races_dir=tmp_path))
    names = []
    for _ in range(3):
        names.append(s.start_recording("race"))
        s.stop_recording()
    assert len(set(names)) == 3


PAGE = Path(__file__).parents[1] / "web" / "static" / "index.html"


def test_page_has_desktop_layout_keyboard_and_dead_man():
    """Responsive page (phone + desktop cockpit), keyboard driving with kill keys, dead man on
    blur / hidden tab, Stop button (REQ-63), KILL on the only screen (REQ-64)."""
    page = PAGE.read_text(encoding="utf-8")
    assert 'name="viewport"' in page and "@media (min-width: 900px)" in page
    assert page.count('id="kill"') == 1 and 'data-cmd="idle"' in page          # KILL, Stop
    for key in ('KeyW', 'ArrowUp', 'KeyA', 'ArrowRight', '"Space"', '"Escape"'):
        assert key in page
    assert 'addEventListener("blur", releaseAll)' in page
    assert '"visibilitychange"' in page and '"/api/kill"' in page


def test_page_phone_driving_screen_has_a_pad_on_each_side():
    """REQ-61 on a phone held sideways: steering in the left column, speed in the right one,
    both on top of the full-screen video."""
    page = PAGE.read_text(encoding="utf-8")
    assert '"steer kill cmds speed" "steer status status speed" "steer . . speed"' in page
    assert "#steerpad { grid-area:steer;" in page and "#speedpad { grid-area:speed;" in page
    assert ".app.driving .view { position:absolute; inset:0;" in page


def test_page_script_parses():
    import re
    import shutil
    import subprocess
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    script = re.search(r"<script>(.*)</script>", PAGE.read_text(encoding="utf-8"), re.S).group(1)
    r = subprocess.run([node, "--check", "--input-type=commonjs", "-"], input=script, text=True,
                       capture_output=True, timeout=30)
    assert r.returncode == 0, r.stderr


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


# ---------------- overnight hardening: kill latch and active neutral ----------------

def test_stale_control_send_after_kill_is_forced_neutral(tmp_path):
    """Race: a control step read mode "manual" and computed the joystick command, then a kill
    landed before its send. The latch in `_send` turns that late send into neutral, so the
    kill's 0 % is the last word (before the fix the late 80 % overwrote it for a frame)."""
    car = FakeCar()
    s = DriveSession(car, Pipeline(), SessionConfig(require_client=False, races_dir=tmp_path))
    s.manual()
    s.kill("test")
    s._send(70.0, 80.0)                       # the stale control step's send
    assert car.cmds[-1][1:] == (50.0, 0.0)
    assert (s.status.wheel, s.status.speed) == (50.0, 0.0)
    s.arm()
    s._send(70.0, 80.0)                       # after arm the latch is gone
    assert car.cmds[-1][1:] == (70.0, 80.0)


def test_kill_race_with_running_control_thread_never_leaves_speed(fake):
    """Many kill / arm / manual cycles while the control thread drives at 80 %: after every
    kill returns, every later command is speed 0 until arm."""
    s, car = fake
    for _ in range(20):
        s.arm()
        assert s.manual()
        s.joystick(50, 80)
        assert _wait(lambda: car.cmds[-1][2] == 80.0, timeout=1.0)
        s.kill("race test")
        n = len(car.cmds)
        time.sleep(0.06)                      # >= one control frame after the kill
        assert all(c[2] == 0.0 for c in car.cmds[n:])
        assert car.cmds[-1][2] == 0.0


def test_killed_car_gets_active_neutral_when_frames_stop(fake):
    """Kill must actively command neutral, not go silent: with the stream stalled the control
    thread sends nothing, so the watchdog re-sends wheel 50 / speed 0 every tick."""
    s, car = fake
    s.manual()
    s.joystick(30, 60)
    assert _wait(lambda: car.cmds[-1][2] == 60.0)
    car.freeze.set()
    s.kill("test")
    time.sleep(0.15)                          # let a frame in flight drain
    t0 = time.perf_counter()
    time.sleep(1.0)
    resent = [c for c in car.cmds if c[0] >= t0]
    assert len(resent) >= 5                   # ~50 ms ticks once frames are 0.5 s stale
    assert all(c[1:] == (50.0, 0.0) for c in resent)


def test_idle_car_gets_active_neutral_when_frames_stop(fake):
    s, car = fake
    car.freeze.set()
    time.sleep(0.15)
    t0 = time.perf_counter()
    time.sleep(1.0)
    resent = [c for c in car.cmds if c[0] >= t0]
    assert resent and all(c[1:] == (50.0, 0.0) for c in resent)
    assert not s.status.watchdog              # the NO FRAMES chip is for driving modes only


class SlowSendCar(FakeCar):
    """set_control blocks for `slow_s` while `slow` is set (a car link that stalls)."""

    def __init__(self):
        super().__init__()
        self.slow = threading.Event()
        self.slow_s = 0.8

    def set_control(self, wheel, speed):
        if self.slow.is_set():
            time.sleep(self.slow_s)
        super().set_control(wheel, speed)


def test_slow_websocket_command_does_not_block_http_kill(tmp_path):
    """A WS command that blocks (car link stalled) runs off the event loop, so the HTTP
    /api/kill fallback and the status push are still served meanwhile."""
    from fastapi.testclient import TestClient

    car = SlowSendCar()
    s = DriveSession(car, Pipeline(), SessionConfig(require_client=False, races_dir=tmp_path))
    try:
        with TestClient(create_app(s)) as c, c.websocket_connect("/ws") as ws:
            ws.receive_json()
            car.slow.set()
            ws.send_json({"type": "cmd", "cmd": "idle"})   # blocks ~0.8 s in set_control
            time.sleep(0.1)
            w0 = time.perf_counter()
            assert c.get("/api/status").status_code == 200
            assert time.perf_counter() - w0 < 0.4               # the loop was not blocked
            car.slow.clear()
    finally:
        s.close()


def test_page_dead_man_kill_and_cap_behaviour():
    """Runs the page script under Node with a stub DOM (web_page_harness.js): throttle ramp and
    release, key auto-repeat, one WS + one HTTP kill per Space press, dead man on context menu,
    blur, hidden tab and Cmd, speed cap 1-9 / 0 with a lower cap applied at once, pad
    pointercancel, long press on a pad, the phone driving screen, no joystick command outside manual mode."""
    import shutil
    import subprocess
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    harness = Path(__file__).with_name("web_page_harness.js")
    r = subprocess.run([node, str(harness), str(PAGE)], text=True, capture_output=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.count("ok ") == 17


def test_hud_steer_values_in_status(tmp_path):
    """S15b: the page draws the wheel from config values in the status, not hardcoded ones: the real car /
    its videos -> sysid 18.7 deg + the CH1 saturation knee (real_car.yaml); the sim -> its own lock, no knee."""
    from app.real.config import RealCarConfig
    from app.web.server import real_steer_hud
    deg, knee = real_steer_hud()
    m = RealCarConfig.from_yaml().mapping
    assert deg == pytest.approx(18.7) and knee == pytest.approx(m.steer_ext_knee)
    cfg = SessionConfig(require_client=False, realtime=False, races_dir=tmp_path)
    sim = build_session("sim", track="oval", cfg=cfg).snapshot()
    assert sim["max_steer_deg"] > 0 and sim["steer_knee"] is None
    p = tmp_path / "v.mp4"
    import cv2
    w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 25.0, (64, 36))
    w.write(np.zeros((36, 64, 3), np.uint8))
    w.release()
    vid = build_session("video", video=p, cfg=cfg).snapshot()
    assert (vid["max_steer_deg"], vid["steer_knee"]) == (round(deg, 2), knee)


def test_hud_is_client_side_only():
    """S15b hard rule: the HUD adds nothing to the frame path; it is SVG in the page, KILL stays on top."""
    page = PAGE.read_text(encoding="utf-8")
    assert 'id="h-speed"' in page and 'id="h-wheel"' in page and "requestAnimationFrame" in page
    assert page.index('id="kill"') > 0 and page.count('id="kill"') == 1
    src = (Path(__file__).parents[1] / "web" / "session.py").read_text(encoding="utf-8")
    assert "max_steer_deg" in src and "hud" not in src.split("def _output_item")[1]


# ---------------- S15f sim track picker + mini-map ----------------

def test_sim_track_picker_switches_and_is_refused_while_busy(tmp_path):
    """S15f: the page restarts the sim on another track without a server restart (a fresh car from the next
    frame); refused while racing, recording or killed (same rule as the profile switch); the mini-map gets the
    running track's centre line and the car's true pose."""
    from fastapi.testclient import TestClient
    cfg = SessionConfig(race_s=30.0, require_client=False, realtime=False, races_dir=tmp_path)
    s = build_session("sim", track="oval", cfg=cfg).start()
    try:
        with TestClient(create_app(s)) as c:
            d = c.get("/api/tracks").json()
            assert d["source"] == "sim" and d["current"] == "oval"
            assert {"oval", "chicane", "m_oval", "x_friend"} <= set(d["tracks"])
            shape = c.get("/api/track_shape").json()
            assert shape["name"] == "oval" and 50 <= len(shape["xy"]) <= 300
            pose = c.get("/api/status").json()["pose"]
            assert set(pose) == {"x", "y", "psi"}
            assert c.post("/api/track/nope").status_code == 404
            old = s.car
            r = c.post("/api/track/chicane").json()
            assert r["ok"] and r["track"] == "chicane"
            assert _wait(lambda: s.car is not old and s.car.track.id == "chicane")
            assert c.get("/api/track_shape").json()["name"] == "chicane"
            assert s.start_race()
            r = c.post("/api/track/oval").json()
            assert not r["ok"] and "racing" in r["message"] and s.status.track == "chicane"
            s.idle()
            s.start_recording()
            r = c.post("/api/track/oval").json()
            assert not r["ok"] and "recording" in r["message"]
            s.stop_recording()
            s.kill("test")
            assert not c.post("/api/track/oval").json()["ok"]
            s.arm()
            assert c.post("/api/track/oval").json()["ok"]
            assert _wait(lambda: s.car.track.id == "oval")
    finally:
        s.close()


def test_sim_real_boards_run_the_real_car(tmp_path):
    """S15i: board #2 is a sim track (the S13t map's points, real size); the real boards run the real micro car
    (car_real_board.yaml), the other tracks the big default car; the steering lock follows the running car."""
    from fastapi.testclient import TestClient
    from app.sim import track_gen
    assert {"x_home", "x_board2", "x_friend", "x_pink"} == set(track_gen.REAL_BOARDS)
    t = track_gen.get_track("x_board2", lane_w=0.35)              # fixed scale: the car's lane does not stretch it
    assert t.lane_w == 0.05 and 3.0 <= t.length <= 3.2
    cfg = SessionConfig(race_s=30.0, require_client=False, realtime=False, races_dir=tmp_path)
    s = build_session("sim", track="x_board2", cfg=cfg).start()
    try:
        assert s.car.car_profile == "real_board" and s.car.car.lane_w_m == 0.05
        board_lock = s.status.max_steer_deg
        with TestClient(create_app(s)) as c:
            assert "x_board2" in c.get("/api/tracks").json()["tracks"]
            assert c.post("/api/track/oval").json()["ok"]
            assert _wait(lambda: s.car.track.id == "oval")
            assert s.car.car_profile == "default" and s.car.car.latency_s == 0.1
            assert s.status.max_steer_deg != board_lock
    finally:
        s.close()


def test_track_picker_on_a_non_sim_source_and_map_images(fake):
    """S15f: a recorded-video / real-car session has no sim tracks (the picker refuses); the real-track map
    picker lists the S13m maps in tracks/ and serves their images behind a name guard."""
    from fastapi.testclient import TestClient
    s, _ = fake
    with TestClient(create_app(s)) as c:
        d = c.get("/api/tracks").json()
        assert d["tracks"] == [] and "x_home" in d["maps"]
        assert not c.post("/api/track/oval").json()["ok"]
        assert c.get("/api/track_shape").status_code == 404
        r = c.get("/api/map/x_home.png")
        assert r.status_code == 200 and r.content[:4] == b"\x89PNG"
        for bad in ("..%2Fx_home.png", "x_home.yaml", "nope.png", "a.b.png"):
            assert c.get(f"/api/map/{bad}").status_code == 404, bad
    assert "pose" not in s.snapshot()


def test_s15f_page_hud_row_and_phone_scroll():
    """S15f: the mini-map sits in the HUD row with the dial and the wheel, above Race left / Laps; the phone
    page scrolls (the setup card was unreachable) with KILL sticky on top; the dial's red zone follows the cap."""
    page = PAGE.read_text(encoding="utf-8")
    hud = page.index('class="hud"')
    assert hud < page.index('id="h-speed"') < page.index('id="h-wheel"') < page.index('id="h-map"') < page.index('id="s-left"')
    assert "overflow-y:auto" in page.split("@media")[0] and "position:sticky" in page
    assert 'id="h-sred"' in page and "tick red" not in page and 'id="h-knee"' in page
    assert 'id="tracksel"' in page and 'id="mapsel"' in page and 'id="profsel"' in page


# ---------------- S15i source picker: sim / video / real car without a server restart ----------------

class StopCar(FakeCar):
    """Logs stop(); `live` like RealCar; `hold_stop` makes stop() wait (a link that is slow to close)."""
    live = True

    def __init__(self):
        super().__init__()
        self.stopped = threading.Event()
        self.in_stop = threading.Event()
        self.hold_stop = None

    def get_frame(self):
        return None if self.stopped.is_set() else super().get_frame()

    def set_control(self, wheel, speed):
        assert not self.stopped.is_set(), "command after the link was closed"
        super().set_control(wheel, speed)

    def stop(self):
        self.in_stop.set()
        if self.hold_stop is not None:
            self.hold_stop.wait(3.0)
        self.stopped.set()


def _fake_builder(tmp_path, cars, calls):
    def build(source, *, track=None, video=None, profile=None, config=None):
        calls.append(source)
        car = cars.pop(0) if cars else StopCar()
        if isinstance(car, Exception):
            raise car
        s = DriveSession(car, Pipeline(), SessionConfig(require_client=False, races_dir=tmp_path))
        s.status.source = source
        return s
    return build


def _fake_switch(tmp_path, cars=(), source="real", link_s=0.5):
    from app.web.server import SourceSwitch
    calls = []
    old_car = StopCar()
    old = DriveSession(old_car, Pipeline(), SessionConfig(require_client=False, races_dir=tmp_path)).start()
    old.status.source = source
    return SourceSwitch(old, _fake_builder(tmp_path, list(cars), calls), link_s=link_s), old, old_car, calls


def test_source_switch_sim_to_video_and_back(tmp_path, monkeypatch):
    """S15i: sim -> a recorded video -> sim on another track from the page, one server: the old session's threads
    and car are closed before the new one starts, and the status follows (source, video / track, steer limits and
    knee, lap counting, the sim mini-map)."""
    from fastapi.testclient import TestClient
    from app.web.server import SourceSwitch, source_builder
    raw = tmp_path / "raw"                      # the sample videos are not in git: a clone has none
    raw.mkdir()
    _mp4(raw / "sample.mp4")
    monkeypatch.setattr("app.web.server.RAW_VIDEOS", raw)
    (tmp_path / "web_manual_20261210_000000").mkdir()
    _mp4(tmp_path / "web_manual_20261210_000000" / "original.mp4", n=40)
    cfg = SessionConfig(require_client=False, realtime=False, races_dir=tmp_path)
    base = len(_drive_threads())
    first = build_session("sim", track="oval", cfg=cfg).start()
    sw = SourceSwitch(first, source_builder(cfg=cfg, track="oval"))
    try:
        with TestClient(create_app(sw)) as c:
            d = c.get("/api/sources").json()
            assert d["source"] == "sim" and d["can_switch"] and "oval" in d["tracks"]
            vids = [v["id"] for v in d["videos"]]
            assert "web_manual_20261210_000000" in vids and any(v.startswith("raw:") for v in vids)
            assert c.post("/api/source/rc").status_code == 404
            assert c.post("/api/source/video?video=..%2Fsecret").status_code == 404
            assert c.post("/api/source/sim?track=nope").status_code == 404
            r = c.post("/api/source/video?video=web_manual_20261210_000000").json()
            assert r["ok"] and r["source"] == "video", r
            st = c.get("/api/status").json()
            assert st["source"] == "video" and st["video"] == "web_manual_20261210_000000"
            assert st["max_steer_deg"] == pytest.approx(18.7) and st["steer_knee"] is not None
            assert st["lap_counting"] is False and "pose" not in st and st["track"] is None
            assert not first.alive and first._stop.is_set() and sw.session is not first
            assert _wait(lambda: sw.session.alive) and len(_drive_threads()) == base + 3
            assert c.get("/api/track_shape").status_code == 404
            assert not c.post("/api/source/video?video=web_manual_20261210_000000").json()["ok"]   # already on it
            vid = sw.session
            r = c.post("/api/source/sim?track=chicane").json()
            assert r["ok"] and not vid.alive
            st = c.get("/api/status").json()
            assert st["source"] == "sim" and st["track"] == "chicane" and st["steer_knee"] is None
            assert st["lap_counting"] is True and c.get("/api/track_shape").json()["name"] == "chicane"
            assert len(_drive_threads()) == base + 3
    finally:
        sw.close()
    assert len(_drive_threads()) == base


def test_source_switch_refused_unless_idle(tmp_path):
    """S15i: same rule as the profile / track switch, plus manual driving and a running board check: nothing is
    built, the old source keeps running."""
    sw, old, _, calls = _fake_switch(tmp_path)
    try:
        old.manual()
        ok, msg = sw.switch("sim")
        assert not ok and "manual" in msg
        assert old.start_race()
        assert not sw.switch("sim")[0]
        old.idle()
        old.start_recording()
        ok, msg = sw.switch("sim")
        assert not ok and "recording" in msg
        old.stop_recording()
        old.kill("t")
        ok, msg = sw.switch("sim")
        assert not ok and "killed" in msg
        old.arm()
        old._bc = []
        assert not sw.switch("sim")[0]
        old._bc = None
        assert not sw.switch("real")[0]                     # already on the real car
        assert calls == [] and sw.session is old and old.alive
    finally:
        sw.close()


def test_switch_from_real_closes_the_link_first(tmp_path):
    """S15i: leaving the real car: speed 0 is the last command, the link is closed, and no command reaches the old
    car after that; then the new source runs Idle."""
    sw, old, old_car, calls = _fake_switch(tmp_path, source="real")
    try:
        ok, msg = sw.switch("sim")
        assert ok, msg
        assert old_car.stopped.is_set() and old_car.cmds[-1][1:] == (50.0, 0.0) and not old.alive
        new = sw.session
        assert new is not old and new.alive and new.status.mode == "idle" and calls == ["sim"]
        n = len(old_car.cmds)
        assert _wait(lambda: len(new.car.cmds) > 5)
        assert len(old_car.cmds) == n                       # nothing more went to the old car
        assert sw.status is new.status and sw.snapshot()["source"] == "sim"
    finally:
        sw.close()


def test_failed_real_switch_keeps_the_old_source(tmp_path):
    """S15i: the car link does not open (no frames: laptop not on the car WiFi) or its constructor raises: the
    switch is refused with a clear message and the old source keeps running untouched."""
    dead = StopCar()
    dead.freeze.set()
    sw, old, old_car, calls = _fake_switch(tmp_path, cars=[dead, ConnectionError("car AP unreachable")], source="sim")
    try:
        ok, msg = sw.switch("real")
        assert not ok and "no frames" in msg and "car WiFi" in msg and "still on sim" in msg
        assert dead.stopped.is_set() and dead.cmds[-1][1:] == (50.0, 0.0)   # neutral, then closed
        ok, msg = sw.switch("real")
        assert not ok and "car AP unreachable" in msg
        assert sw.session is old and old.alive and not old_car.stopped.is_set() and sw.pending is None
        n = len(old_car.cmds)
        assert _wait(lambda: len(old_car.cmds) > n + 3)     # the old source still runs
    finally:
        sw.close()


def test_kill_during_a_switch(tmp_path):
    """S15i: KILL works at every moment: during the link check it aborts the switch (old killed, new closed); while
    the old source is closing it also latches the new session, which then starts killed."""
    slow = StopCar()
    gate = threading.Event()
    orig = slow.get_frame
    slow.get_frame = lambda: (gate.wait(2.0), orig())[1]
    sw, old, old_car, _ = _fake_switch(tmp_path, cars=[slow], source="sim", link_s=3.0)
    try:
        th = threading.Thread(target=lambda: setattr(th, "res", sw.switch("real")))
        th.start()
        time.sleep(0.2)                                     # inside the link check
        sw.kill("t")
        gate.set()
        th.join(5)
        assert not th.res[0] and "killed" in th.res[1]
        assert old.status.mode == "killed" and slow.stopped.is_set() and sw.session is old
    finally:
        sw.close()
    sw, old, old_car, _ = _fake_switch(tmp_path, source="sim")
    try:
        old_car.hold_stop = threading.Event()
        th = threading.Thread(target=lambda: setattr(th, "res", sw.switch("real")))
        th.start()
        assert old_car.in_stop.wait(3.0)                    # the old source is closing
        sw.kill("t")
        old_car.hold_stop.set()
        th.join(5)
        assert th.res[0] and sw.session.status.mode == "killed"
        assert _wait(lambda: sw.session.car.cmds and sw.session.car.cmds[-1][2] == 0.0)
    finally:
        sw.close()


def test_bare_session_app_cannot_switch(fake):
    """A plain DriveSession (tests, scripts) has no builder: the page hides the picker, the switch refuses."""
    from fastapi.testclient import TestClient
    s, _ = fake
    with TestClient(create_app(s)) as c:
        assert c.get("/api/sources").json()["can_switch"] is False
        assert not c.post("/api/source/sim").json()["ok"]
        assert c.post("/api/kill").json()["ok"] and s.status.mode == "killed"


# ---------------- S15c race library ----------------

def _git(cwd, *args):
    import subprocess
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


def _mp4(path, n=3):
    import cv2
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 25.0, (64, 36))
    for _ in range(n):
        w.write(np.zeros((36, 64, 3), np.uint8))
    w.release()


@pytest.fixture
def lib_app(tmp_path):
    """A git repo with races/: two bundles, a non-web_ folder, a phone video; app on an unstarted session."""
    import json
    from fastapi.testclient import TestClient
    repo = tmp_path / "repo"
    races = repo / "races"
    races.mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    (repo / "f.txt").write_text("x")
    _git(repo, "add", "f.txt")
    _git(repo, "commit", "-qm", "init")
    for name in ("web_manual_20261208_175621", "web_manual_20261208_164301"):
        d = races / name
        d.mkdir()
        (d / "summary.json").write_text(json.dumps({"duration_s": 74.5, "source": "RealCar"}))
        (d / "telemetry.csv").write_text("time,frame,wheel,speed\n0,0,50,0\n")
        (d / "debug.csv").write_text("a\n1\n")
        _mp4(d / "original.mp4")
    (races / "other").mkdir()
    (races / "other" / "summary.json").write_text("{}")
    (races / "secret.txt").write_text("s")
    _mp4(races / "20261208_175635.mp4")
    _mp4(races / "20261208_093606.mp4")
    s = DriveSession(FakeCar(), Pipeline(), SessionConfig(require_client=False, races_dir=races))
    with TestClient(create_app(s)) as c:
        yield c, s, races, repo


def test_library_path_guard(lib_app):
    """S15c: one file directly inside a web_* bundle folder; '..', absolute paths, folders, non-web_ -> 404."""
    from app.web.library import Library, LibraryError
    c, s, races, _ = lib_app
    b = "web_manual_20261208_175621"
    r = c.get(f"/api/bundle/{b}/file/telemetry.csv?dl=1")
    assert r.status_code == 200 and r.text.startswith("time,frame")
    assert "attachment" in r.headers["content-disposition"]
    for bad in (f"/api/bundle/{b}/file/..%2Fsecret.txt", f"/api/bundle/{b}/file/..%5Csecret.txt",
                f"/api/bundle/{b}/file/%2E%2E", f"/api/bundle/other/file/summary.json",
                f"/api/bundle/..%2Fother/file/summary.json", f"/api/bundle/{b}/file/nope.csv",
                f"/api/bundle/{b}/file/C:%5CWindows%5Cwin.ini", f"/api/bundle/{b}/file/%2Fetc%2Fpasswd",
                "/api/bundle/other/logs", "/api/bundle/..%2Fsecret.txt/logs",
                "/api/phone/..%2Fsecret.txt", "/api/phone/secret.txt", "/api/bundle/other"):
        assert c.get(bad).status_code == 404, bad
    lib = Library(races)
    for name, f in ((b, "../secret.txt"), (b, str((races / "secret.txt").resolve())), ("../races/" + b, "debug.csv"),
                    ("other", "summary.json"), (b, ".")):
        with pytest.raises(LibraryError):
            lib.bundle_file(name, f)


def test_library_logs_zip_has_no_video_and_range_seeks(lib_app):
    c, *_ = lib_app
    b = "web_manual_20261208_175621"
    z = zipfile.ZipFile(io.BytesIO(c.get(f"/api/bundle/{b}/logs").content))
    assert sorted(n.split("/")[1] for n in z.namelist()) == ["debug.csv", "summary.json", "telemetry.csv"]
    r = c.get(f"/api/bundle/{b}/file/original.mp4", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100 and r.headers["content-range"].startswith("bytes 0-99/")
    assert c.get("/library").status_code == 200


def test_library_tags_note_filter_and_phone(lib_app):
    import json
    c, s, races, _ = lib_app
    b = "web_manual_20261208_175621"
    r = c.post(f"/api/bundle/{b}/meta", json={"tags": ["Exit", "friend-track", "exit"], "note": "2 laps"})
    assert r.status_code == 200 and r.json()["tags"] == ["exit", "friend-track"]
    meta = json.loads((races / b / "tags.json").read_text())
    assert meta == {"tags": ["exit", "friend-track"], "note": "2 laps", "phone": None}
    assert c.post(f"/api/bundle/{b}/meta", json={"tags": ["bad tag!"]}).status_code == 400
    assert c.post("/api/bundle/other/meta", json={"tags": ["x"]}).status_code == 404
    # suggestions = tags used on any bundle; the page filters on the tags of each entry
    c.post("/api/bundle/web_manual_20261208_164301/meta", json={"tags": ["exit"]})
    lst = c.get("/api/library").json()
    assert lst["tags"] == ["exit", "friend-track"]
    assert {x["id"] for x in lst["bundles"] if "friend-track" in x["tags"]} == {b}
    assert [f["codec"] for f in lst["bundles"][0]["files"] if f["name"] == "original.mp4"] == ["mp4v"]
    # phone video: picker sorted by time from the bundle, offset stored, served with Range; detach
    vids = c.get(f"/api/phone_videos?bundle={b}").json()
    assert [v["file"] for v in vids] == ["20261208_175635.mp4", "20261208_093606.mp4"] and vids[0]["dt_s"] == 14
    r = c.post(f"/api/bundle/{b}/meta", json={"phone": {"file": "20261208_175635.mp4", "offset_s": -14}})
    assert r.json()["phone"] == {"file": "20261208_175635.mp4", "offset_s": -14.0}
    assert c.post(f"/api/bundle/{b}/meta", json={"phone": {"file": "../secret.txt"}}).status_code == 404
    assert c.get("/api/phone/20261208_175635.mp4", headers={"Range": "bytes=0-9"}).status_code == 206
    assert json.loads((races / b / "tags.json").read_text())["tags"] == ["exit", "friend-track"]   # kept
    assert c.post(f"/api/bundle/{b}/meta", json={"phone": None}).json()["phone"] is None


def test_library_best_makes_local_git_tag_push_only_on_request(lib_app, tmp_path):
    c, s, races, repo = lib_app
    b, old = "web_manual_20261208_175621", "web_manual_20261208_164301"
    _git(repo, "tag", "-a", "best-run-20261208-1642", "-m", f"Best drive so far, recording races/{old}, phone x")
    lst = {x["id"]: x for x in c.get("/api/library").json()["bundles"]}
    assert lst[old]["tags"] == ["best"] and lst[old]["git_tag"] == "best-run-20261208-1642"    # read from git
    r = c.post(f"/api/bundle/{b}/meta", json={"tags": ["best"], "note": "16.4 s laps"}).json()
    assert "best-run-20261208-1756" in r["message"]
    msg = _git(repo, "tag", "-l", "-n9", "best-run-20261208-1756")
    assert f"races/{b}" in msg and "16.4 s laps" in msg
    assert _git(repo, "cat-file", "-t", "best-run-20261208-1756").strip() == "tag"          # annotated
    c.post(f"/api/bundle/{b}/meta", json={"tags": ["best", "x"]})                           # no second tag
    assert _git(repo, "tag", "-l", "best-run-*").split() == ["best-run-20261208-1642", "best-run-20261208-1756"]
    assert c.post(f"/api/bundle/{b}/meta", json={"tags": ["x"]}).status_code == 409         # git tag names it
    # push: nothing was pushed by tagging; the explicit push goes to the remote
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    _git(repo, "remote", "add", "origin", str(remote))
    assert _git(remote, "tag", "-l").split() == []
    assert c.post("/api/git/push/not-a-best-tag").status_code == 404
    assert c.post("/api/git/push/best-run-20261208-1756").json()["ok"]
    assert _git(remote, "tag", "-l").split() == ["best-run-20261208-1756"]


def test_library_heavy_work_refused_while_driving(lib_app):
    """S15c hard rule: no zip / video / git while racing, driving or recording; logs and tags still work."""
    c, s, races, repo = lib_app
    b = "web_manual_20261208_175621"
    for mode in ("race", "manual"):
        s.status.mode = mode
        assert c.get("/api/library").json()["busy"] == {"race": "racing", "manual": "driving (manual)"}[mode]
        for url in (f"/api/bundle/{b}", f"/api/bundle/{b}/file/original.mp4", "/api/phone/20261208_175635.mp4"):
            assert c.get(url).status_code == 409, (mode, url)
        assert c.post(f"/api/bundle/{b}/meta", json={"tags": ["best"]}).status_code == 409
        assert _git(repo, "tag", "-l").split() == []
        assert c.get(f"/api/bundle/{b}/file/debug.csv").status_code == 200
        assert c.get(f"/api/bundle/{b}/logs").status_code == 200
        assert c.post(f"/api/bundle/{b}/meta", json={"tags": ["exit"]}).status_code == 200
    s.status.mode, s.status.recording = "idle", "web_manual_x"
    assert c.get(f"/api/bundle/{b}").status_code == 409
    s.status.recording = None
    assert c.get(f"/api/bundle/{b}").status_code == 200
    assert c.get("/api/library").json()["busy"] == ""


def test_library_page_is_separate_from_the_drive_page():
    """The drive page only links to the library (no inputs there: typing a tag must never drive / kill)."""
    page = PAGE.read_text(encoding="utf-8")
    assert 'href="/library"' in page and "<input" not in page and "<textarea" not in page
    lib = (PAGE.parent / "library.html").read_text(encoding="utf-8")
    assert "/ws" not in lib and "/api/kill" not in lib and "confirm(" in lib


def test_pages_are_not_served_from_a_stale_cache(lib_app):
    """After an update the browser must show the new page on a plain visit (no hard refresh)."""
    client = lib_app[0]
    for url in ("/", "/library"):
        r = client.get(url)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"


def test_library_page_script_parses():
    import re
    import shutil
    import subprocess
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    script = re.search(r"<script>(.*)</script>", (PAGE.parent / "library.html").read_text(encoding="utf-8"), re.S).group(1)
    r = subprocess.run([node, "--check", "--input-type=commonjs", "-"], input=script, text=True, encoding="utf-8",
                       capture_output=True, timeout=30)
    assert r.returncode == 0, r.stderr


def test_lan_address_is_an_address_a_phone_can_use(monkeypatch):
    """Printed at start-up for a phone on the same network; never localhost, and no network is not an error."""
    import socket

    from app.web import server

    class Sock:
        ip = "192.168.1.139"

        def __init__(self, *a): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def getsockname(self): return (self.ip, 1)

        def connect(self, addr):
            if self.ip is None:
                raise OSError("network is unreachable")

    monkeypatch.setattr(socket, "socket", Sock)
    assert server.lan_address() == "192.168.1.139"
    for ip in ("127.0.0.1", "0.0.0.0", None):
        Sock.ip = ip
        assert server.lan_address() is None
