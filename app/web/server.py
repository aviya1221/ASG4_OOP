"""Web app (S11): phone UI for driving, racing and recording, over one `DriveSession`.

    python -m app.web.server [--source sim|video|real] [--track video] [--video data/raw/sample_fpv.mp4]
        [--real-config app/real/config/real_car.yaml]
        [--controller pd|pp] [--config app/control/config/tuned_real_comp.yaml | --profile race_default]
        [--profiles app/control/config/profiles.yaml] [--host 0.0.0.0] [--port 8000] [--no-client-watchdog]
        [--race-client-watchdog]

The page works on a phone (touch pads) and on a laptop (cockpit layout, keyboard driving:
W/A/S/D or arrows, Space/Esc = KILL). A page that goes silent for 1 s kills manual driving;
during an autonomous race it only shows "phone link lost" (`--race-client-watchdog` kills).

Open http://<laptop-ip>:8000 on the phone (USB tethering: the laptop's address on the
tethering interface; allow the port in the Windows firewall for it), or http://localhost:8000.

Endpoints
- `GET /`                 single touch page (static/index.html)
- `GET /video.mjpg`       live overlay, MJPEG
- `WS  /ws`               client -> server: {"type": "joy", "wheel", "speed"}, {"type": "ping"},
                          any message may carry "cap" (0..100 %: the speed cap, also applied in a race),
                          {"type": "cmd", "cmd": "kill|arm|manual|idle|race|record|stop_record"};
                          server -> client: status JSON at 10 Hz
- `POST /api/<cmd>`       same commands over HTTP (kill, arm, manual, idle, race, record, stop_record)
- `GET /api/status`, `GET /api/bundles`, `GET /api/bundle/<id>` (zip download; refused while driving)
- S15c race library (`app/web/library.py`, page `GET /library`): `GET /api/library` (bundles + tags, notes,
  phone link, files with codec), `GET /api/bundle/<id>/file/<name>[?dl=1]` (one file, HTTP Range),
  `GET /api/bundle/<id>/logs` (csv + json zip, no video), `POST /api/bundle/<id>/meta` {tags, note, phone}
  (tags.json; `best` -> local git tag), `GET /api/phone_videos?bundle=<id>`, `GET /api/phone/<file.mp4>`,
  `POST /api/git/push/<best-run-tag>`. Videos, zips and git are refused while racing / driving / recording.
- `GET /api/profiles`     config profiles (S15d, `profiles.yaml`) + the current one
- `POST /api/board_check?seconds=5` paper / ink / contrast read-out + recommended profile (S15d; the car
                          stands on the start line; not while racing; the profile is NOT changed)
- `POST /api/profile/<name>` run that profile's config from the next frame (a fresh pipeline; refused
                          while racing, recording or killed); the name goes into the status and the bundle's summary.json
- S15f track picker + mini-map: `GET /api/tracks` (source, running sim track, sim track names, map names),
  `POST /api/track/<name>` (sim only: restart the sim on that track from the next frame; refused while racing,
  recording or killed), `GET /api/track_shape` (the running sim track's centre line, metres),
  `GET /api/maps`, `GET /api/map/<name>.png` (the S13m map images in tracks/, for the real-track picker)
- S15i source picker: `GET /api/sources` (running source, sim tracks, recorded videos), `POST /api/source/<sim|video|real>
  [?track=<sim track>][&video=<id>]`: close the running source and open the new one without a server restart
  (`SourceSwitch`: refused unless Idle; the new source must deliver a frame within 4 s, else the old one stays)

Laptop-local kill: in the server's console, press k, space or Enter (the phone -> laptop
link can fail; the client watchdog also kills when the phone goes silent while driving
manually). Malformed WebSocket messages are ignored; they never close the link.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import socket
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
from fastapi import Body, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response, StreamingResponse

from app.car_interface import VideoFileCar
from app.pipeline import Pipeline
from app.web.library import Library, LibraryError
from app.web.session import DriveSession, SessionConfig

STATIC = Path(__file__).parent / "static"
MAPS_DIR = Path(__file__).resolve().parents[2] / "tracks"     # S13m map library (<name>.yaml + <name>.png)
MAP_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
RAW_VIDEOS = Path(__file__).resolve().parents[2] / "data" / "raw"   # S15i video picker: data/raw/*.mp4
VIDEO_ID = re.compile(r"^(raw:)?[A-Za-z0-9_-]{1,80}$")
SOURCES = ("sim", "video", "real")
COMMANDS = ("kill", "arm", "manual", "idle", "race", "record", "stop_record")


def idle_reason(s: DriveSession) -> str:
    """S15i: why the source must not be switched now ("" = Idle): racing, manual, recording, killed, board check."""
    with s._lock:
        busy = s._busy_reason()
        if not busy and s.status.mode == "manual":
            busy = "driving (manual): stop first"
        if not busy and s._bc is not None:
            busy = "a board check is running"
    return busy


def first_frame(car, timeout_s: float) -> bool:
    """S15i link check: True when `car` delivers a frame within `timeout_s` (real car: laptop on the car WiFi)."""
    end = time.perf_counter() + timeout_s
    wait = getattr(car, "wait_frame", None)
    while time.perf_counter() < end:
        if wait is not None:
            wait(0.1)
        if car.get_frame() is not None:
            return True
        if wait is None:
            if not getattr(car, "live", False):
                return False                  # a file / sim source that gives no frame now never will
            time.sleep(0.02)
    return False


class SourceSwitch:
    """S15i: the app's one live `DriveSession` and the switch between sources (sim / video / real car) without a
    server restart. Every attribute not defined here is read from the running session, so the endpoints, the
    WebSocket and the console kill always talk to the session that runs now.

    A switch builds a brand-new session (`build_session`, not started), checks that its source delivers a frame,
    then closes the old session completely (kill: speed 0 sent, threads joined, car / link stopped) and only then
    starts the new one. Refused unless the old session is Idle; one switch at a time. KILL during a switch reaches
    both sessions (`kill` below), so the new one starts latched when a kill landed meanwhile; a kill before the new
    session exists makes the old one non-Idle, which aborts the switch."""

    def __init__(self, session: DriveSession, build=None, link_s: float = 4.0):
        self.__dict__.update(session=session, build=build, link_s=link_s, pending=None,
                             _switch_lock=threading.Lock(), _stop=threading.Event(), switching="")

    def __getattr__(self, name):              # only for names not set on the switch itself
        return getattr(self.__dict__["session"], name)

    def kill(self, reason: str = "button") -> float:
        ms = self.session.kill(reason)
        p = self.pending
        if p is not None:
            p.kill(reason)
        return ms

    def close(self) -> None:
        self._stop.set()
        p = self.pending
        if p is not None:
            p.close()
        self.session.close()

    def switch(self, source: str, track: str | None = None, video: str | None = None) -> tuple[bool, str]:
        if self.build is None:
            return False, "this server cannot switch sources"
        if source not in SOURCES:
            return False, f"unknown source {source}"
        if not self._switch_lock.acquire(blocking=False):
            return False, "a source switch is already running"
        try:
            old = self.session
            busy = idle_reason(old)
            if busy:
                return False, busy
            cur = old.status.source
            if source == cur == "sim":                # same source: the S15f track picker does it in place
                return old.set_track(track) if track and track != old.status.track else (False, "already on the sim")
            if source == cur == "real":
                return False, "already on the real car"
            if source == cur == "video" and (video or None) == old.status.video:
                return False, "already on this video"
            self.switching = source
            try:
                new = self.build(source, track=track, video=video, profile=old.status.profile,
                                 config=old._profile_config)
            except Exception as e:  # noqa: BLE001  e.g. the car link cannot open: stay on the old source
                return False, f"{source} failed ({type(e).__name__}: {e}); still on {cur}"
            try:
                new._send(50.0, 0.0)                  # active neutral before anything else
                ok = first_frame(new.car, self.link_s)
            except Exception as e:  # noqa: BLE001
                ok, why = False, f"{type(e).__name__}: {e}"
            else:
                why = f"no frames in {self.link_s:.0f} s" + (" (laptop on the car WiFi?)" if source == "real" else "")
            if ok:
                self.pending = new                    # from here a KILL reaches the new session too
                busy = idle_reason(old)               # a kill / race may have landed while it was built
                ok, why = not busy, busy
            if not ok:
                self.pending = None
                new.car.stop()
                return False, f"{source} refused: {why}; still on {cur}"
            try:
                old.close()                           # speed 0 sent, threads joined, the old car / link closed
            finally:
                new.start()
                self.session = new
                self.pending = None
            new.status.message = f"source {source}" + (f" ({new.status.track})" if source == "sim" else
                                                        f" ({new.status.video})" if source == "video" else "")
            return True, source
        finally:
            self.switching = ""
            self._switch_lock.release()


def list_videos(races_dir: Path) -> list[dict]:
    """S15i video picker: data/raw/*.mp4 (id `raw:<stem>`) and the race bundles' original.mp4 (id = bundle name),
    newest bundle first."""
    out = [{"id": f"raw:{p.stem}", "label": f"{p.stem} (data/raw)"} for p in sorted(RAW_VIDEOS.glob("*.mp4"))
           if VIDEO_ID.match(f"raw:{p.stem}")]
    bundles = [d for d in Path(races_dir).glob("web_*") if (d / "original.mp4").is_file() and VIDEO_ID.match(d.name)]
    for d in sorted(bundles, key=lambda d: d.name.split("_", 2)[-1], reverse=True):
        out.append({"id": d.name, "label": d.name.removeprefix("web_")})
    return out


def video_path(vid: str, races_dir: Path) -> Path | None:
    """S15i: the file of a video id from `list_videos` (None = no such video; ids never contain a path)."""
    if not VIDEO_ID.match(vid or ""):
        return None
    p = RAW_VIDEOS / f"{vid[4:]}.mp4" if vid.startswith("raw:") else Path(races_dir) / vid / "original.mp4"
    return p if p.is_file() else None


def video_id(path: Path | None) -> str:
    """S15i: the picker id of a `--video` path (data/raw/<x>.mp4 -> raw:<x>, races/<bundle>/original.mp4 -> <bundle>)."""
    p = Path(path or RAW_VIDEOS / "sample_fpv.mp4").resolve()
    if p.parent == RAW_VIDEOS.resolve():
        return f"raw:{p.stem}"
    return p.parent.name if p.name == "original.mp4" else p.stem


def run_command(s: DriveSession, cmd: str, source: str = "web") -> dict:
    if cmd == "kill":
        return {"ok": True, "kill_ms": round(s.kill(source), 2)}
    if cmd == "arm":
        s.arm()
    elif cmd == "manual":
        return {"ok": s.manual()}
    elif cmd == "idle":
        s.idle()
    elif cmd == "race":
        return {"ok": s.start_race()}
    elif cmd == "record":
        return {"ok": True, "name": s.start_recording()}
    elif cmd == "stop_record":
        s.stop_recording()
    else:
        raise KeyError(cmd)
    return {"ok": True}


def parse_message(text: str | None) -> dict | None:
    """One WebSocket text message as a dict, or None when it is not a JSON object."""
    if not text:
        return None
    try:
        msg = json.loads(text)
    except ValueError:
        return None
    return msg if isinstance(msg, dict) else None


def create_app(session: DriveSession | SourceSwitch) -> FastAPI:
    """`session`: a `SourceSwitch` (S15i: the page can change the source) or a bare `DriveSession` (no switching).
    Every endpoint reads the running session through the switch, so it follows a source switch."""
    if not isinstance(session, SourceSwitch):
        session = SourceSwitch(session)
    app = FastAPI(title="Amazing Race")
    app.state.switch = session
    app.state.session = session
    # S15c: the browser asks again for each page (a 304 when unchanged), so a new page shows without a hard refresh
    no_cache = {"Cache-Control": "no-cache"}

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html", headers=no_cache)

    @app.get("/api/status")
    def status():
        return session.snapshot()

    @app.post("/api/{cmd}")
    def command(cmd: str):
        if cmd not in COMMANDS:
            raise HTTPException(404, f"unknown command {cmd}")
        return run_command(session, cmd)

    @app.get("/api/bundles")
    def bundles():
        return session.bundles()

    lib = Library(session.cfg.races_dir, busy=lambda: library_busy(session))
    app.state.library = lib

    @app.get("/api/bundle/{name}")
    def bundle(name: str):
        _lib(lib.check_free)                 # S15c: no zipping while the car drives
        try:
            z = session.bundle_zip(name)
        except FileNotFoundError:
            raise HTTPException(404, "no such bundle") from None
        return FileResponse(z, media_type="application/zip", filename=z.name)

    # ---- S15c race library (own page; reads / writes bundle folders only) ----
    @app.get("/library")
    def library_page():
        return FileResponse(STATIC / "library.html", headers=no_cache)

    @app.get("/api/library")
    def library_list():
        return {**lib.list(), "busy": library_busy(session)}   # the page says why videos / zips wait

    @app.get("/api/bundle/{name}/file/{fname}")
    def bundle_file(name: str, fname: str, dl: int = 0):
        p = _lib(lib.bundle_file, name, fname)
        return FileResponse(p, filename=p.name if dl else None,
                            content_disposition_type="attachment" if dl else "inline")

    @app.get("/api/bundle/{name}/logs")
    def bundle_logs(name: str):
        data = _lib(lib.logs_zip, name)
        return Response(data, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}_logs.zip"'})

    @app.post("/api/bundle/{name}/meta")
    def bundle_meta(name: str, body: dict = Body(...)):
        phone = body.get("phone", False) if "phone" in body else False
        return _lib(lib.update, name, tags=body.get("tags"), note=body.get("note"), phone=phone)

    @app.get("/api/phone_videos")
    def phone_videos(bundle: str | None = None):
        return lib.phone_videos(bundle)

    @app.get("/api/phone/{fname}")
    def phone_video(fname: str, dl: int = 0):
        _lib(lib.check_free)
        p = _lib(lib.phone_file, fname)
        return FileResponse(p, filename=p.name if dl else None,
                            content_disposition_type="attachment" if dl else "inline")

    @app.post("/api/git/push/{tag}")
    def push_tag(tag: str):
        return {"ok": True, "message": _lib(lib.push_tag, tag)}

    @app.get("/api/profiles")
    def profiles():
        names = session.profiles
        return {"current": session.status.profile, "default": session.default_profile,
                "profiles": [p.summary() for p in names.values()]}

    @app.post("/api/board_check")
    def board_check(seconds: float = 5.0):
        return session.board_check(min(max(seconds, 0.5), 10.0))

    @app.post("/api/profile/{name}")
    def pick_profile(name: str):
        names = session.profiles
        if name not in names:
            raise HTTPException(404, f"unknown profile {name}")
        ok, msg = session.set_profile(name, names[name].config.as_posix())
        return {"ok": ok, "profile": session.status.profile, "message": msg}

    # ---- S15f: sim track picker + mini-map ----
    @app.get("/api/tracks")
    def tracks():
        return {"source": session.status.source, "current": session.status.track,
                "tracks": list(session.track_names), "maps": list_maps()}

    @app.post("/api/track/{name}")
    def pick_track(name: str):
        if session.make_track_car is not None and name not in session.track_names:
            raise HTTPException(404, f"unknown track {name}")
        ok, msg = session.set_track(name)
        return {"ok": ok, "track": session.status.track, "message": msg}

    @app.get("/api/track_shape")
    def track_shape():
        car = session._next_car or session.car
        trk = getattr(car, "track", None)
        if trk is None or session.make_track_car is None:
            raise HTTPException(404, "no sim track")
        return centre_line(session.status.track or trk.id, trk)

    # ---- S15i: source picker (sim / video / real car) ----
    @app.get("/api/sources")
    def sources():
        st = session.status
        return {"source": st.source, "sources": list(SOURCES), "can_switch": session.build is not None,
                "track": st.track, "video": st.video, "switching": session.switching,
                "tracks": list(session.track_names or SIM_TRACKS), "videos": list_videos(session.cfg.races_dir)}

    @app.post("/api/source/{name}")
    def pick_source(name: str, track: str | None = None, video: str | None = None):
        if name not in SOURCES:
            raise HTTPException(404, f"unknown source {name}")
        if name == "sim" and track is not None and track not in SIM_TRACKS + tuple(session.track_names):
            raise HTTPException(404, f"unknown track {track}")
        if name == "video" and video is not None and video_path(video, session.cfg.races_dir) is None:
            raise HTTPException(404, "no such video")
        ok, msg = session.switch(name, track=track, video=video)
        return {"ok": ok, "source": session.status.source, "message": msg}

    @app.get("/api/maps")
    def maps():
        return list_maps()

    @app.get("/api/map/{fname}")
    def map_png(fname: str):
        name = fname[:-4] if fname.endswith(".png") else ""
        if not MAP_NAME.match(name) or not (MAPS_DIR / f"{name}.png").is_file():
            raise HTTPException(404, "no such map")
        return FileResponse(MAPS_DIR / f"{name}.png", media_type="image/png")

    @app.get("/video.mjpg")
    async def video():
        async def frames():
            seq, src = 0, None
            while True:
                s = session.session                    # S15i: follows a source switch (new session, own seq)
                if s is not src:
                    seq, src = 0, s
                new_seq, jpg = await asyncio.to_thread(s.wait_jpeg, seq, 1.0)
                if session._stop.is_set():
                    return
                if new_seq == seq:
                    await asyncio.sleep(0.05)          # no new frame (or the old session is closing)
                    continue
                seq = new_seq
                if jpg is not None:
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                           + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
        return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        session.heartbeat()

        async def push():
            try:
                while True:
                    await sock.send_text(json.dumps(session.snapshot(), default=float))
                    await asyncio.sleep(0.1)
            except Exception:  # noqa: BLE001  socket gone: the receive loop ends the handler
                return

        pusher = asyncio.create_task(push())
        try:
            while True:
                raw = await sock.receive()
                if raw.get("type") == "websocket.disconnect":
                    break
                msg = parse_message(raw.get("text"))
                if msg is None:
                    continue                      # malformed message: ignore it, keep the link
                kind = msg.get("type")
                if kind == "joy":
                    try:
                        session.joystick(float(msg.get("wheel", 50)), float(msg.get("speed", 0)))
                    except (TypeError, ValueError):
                        continue
                elif kind == "cmd" and msg.get("cmd") in COMMANDS:
                    session.heartbeat()
                    # off the event loop: a command can block (car lock, recorder queue) and a
                    # blocked loop would also stall the HTTP /api/kill fallback and the push
                    res = await asyncio.to_thread(run_command, session, msg["cmd"])
                    await sock.send_text(json.dumps({"reply": msg["cmd"], **res}))
                else:
                    session.heartbeat()
                if "cap" in msg:                  # the page's speed cap also caps the race (S13r)
                    try:
                        session.set_race_cap(float(msg["cap"]))
                    except (TypeError, ValueError):
                        pass
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            pusher.cancel()

    return app


def list_maps() -> list[str]:
    """S15f: map names in tracks/ that have both the yaml and the png (S13m format)."""
    return sorted(p.stem for p in MAPS_DIR.glob("*.yaml") if (MAPS_DIR / f"{p.stem}.png").is_file())


def centre_line(name: str, trk, max_pts: int = 300) -> dict:
    """S15f: a sim track's centre line for the page's mini-map, at most `max_pts` points (metres, y up)."""
    xy = np.asarray(trk.xy)[: trk.n]
    step = max(1, int(np.ceil(len(xy) / max_pts)))
    return {"name": name, "lane_w": round(float(trk.lane_w), 4),
            "xy": np.round(xy[::step], 4).tolist()}


def library_busy(s: DriveSession) -> str:
    """S15c: why the library must not zip / serve videos / run git now ("" = free): the car drives."""
    st = s.status
    if st.mode == "race":
        return "racing"
    if st.mode == "manual":
        return "driving (manual)"
    return "recording" if st.recording else ""


def _lib(fn, *args, **kw):
    """Run a library call; its refusals become HTTP errors."""
    try:
        return fn(*args, **kw)
    except LibraryError as e:
        raise HTTPException(e.status, str(e)) from None


def local_kill_thread(session: DriveSession) -> threading.Thread:
    """Console kill on the laptop: k / space / Enter kills, a arms again."""
    def loop():
        try:
            import msvcrt  # Windows: single key, no Enter needed
            while not session._stop.is_set():
                if msvcrt.kbhit():
                    ch = msvcrt.getwch().lower()
                    if ch in ("k", " ", "\r"):
                        print(f"[local kill] {session.kill('laptop key'):.1f} ms", flush=True)
                    elif ch == "a":
                        session.arm()
                        print("[armed]", flush=True)
                session._stop.wait(0.02)
        except ImportError:
            for line in sys.stdin:
                if line.strip().lower() == "a":
                    session.arm()
                else:
                    print(f"[local kill] {session.kill('laptop key'):.1f} ms", flush=True)

    th = threading.Thread(target=loop, name="local-kill", daemon=True)
    th.start()
    return th


def controller_cfgs(config: Path | None, controller: str) -> dict:
    """Pipeline kwargs from a tuned controller file (same loading as eval_sim / benchmark); {} = defaults.
    S13r: the web app ignored the tuned configs, so a real race ran the code-default gains."""
    if not config:
        return {}
    from app.control.pd_image import PDImageConfig
    from app.control.pure_pursuit import PurePursuitConfig
    from app.control.selector import SelectorConfig
    from app.vision.bev import SanityConfig
    from app.vision.edge_track import EdgeTrackConfig
    from app.vision.lane_detector import DetectorConfig
    out = {"edge_cfg": EdgeTrackConfig.from_yaml(config),
           "pd_cfg": PDImageConfig.from_yaml(config), "pp_cfg": PurePursuitConfig.from_yaml(config),
           "sel_cfg": SelectorConfig.from_yaml(config, controller), "sanity_cfg": SanityConfig.from_yaml(config)}
    det_over = DetectorConfig.overrides(config)     # S14v: optional `detector:` section; absent = real.yaml
    if det_over:
        out["det_cfg"] = replace(DetectorConfig.from_yaml(), **det_over)
    return out


def _sim_tracks() -> tuple[str, ...]:
    from app.sim import track_gen
    return track_gen.ALL + track_gen.MICRO_ALL + track_gen.TRACED


SIM_TRACKS = _sim_tracks()        # S15f picker: big, micro and traced sim tracks (track_gen names)


def build_session(source: str, *, track: str = "video", video: Path | None = None, controller: str = "pd",
                  seed: int = 0, cfg: SessionConfig | None = None, real_config: Path | None = None,
                  config: Path | None = None, profile: str | None = None,
                  profiles: dict | None = None, default_profile: str | None = None,
                  track_map: str | None = None) -> DriveSession:
    """`config`: a tuned controller file (e.g. app/control/config/tuned_real_comp.yaml); None = code defaults.
    `profiles` ({name: Profile}, S15d): the picker's choices; `profile` = start on that one (overrides `config`)."""
    s = _build(source, track=track, video=video, controller=controller, seed=seed, cfg=cfg,
               real_config=real_config, config=profiles[profile].config if profile else config)
    s.status.source = source
    if s.status.max_steer_deg is None:              # video / real: the real car's sysid values
        s.status.max_steer_deg, s.status.steer_knee = real_steer_hud(real_config)
    if track_map:
        s.progress = map_progress(source, track_map, s)
        s._reset_progress = True
    if profiles:
        s.profiles, s.default_profile = profiles, default_profile
        s.make_pipe = lambda name: Pipeline(controller=controller, **controller_cfgs(profiles[name].config, controller))
        if profile:
            s.status.profile, s._profile_config = profile, profiles[profile].config.as_posix()
        elif config:
            same = [n for n, p in profiles.items() if p.config.resolve() == Path(config).resolve()]
            s.status.profile = same[0] if same else f"file:{Path(config).stem}"
            s._profile_config = Path(config).as_posix()
    elif config:
        s.status.profile, s._profile_config = f"file:{Path(config).stem}", Path(config).as_posix()
    return s


def source_builder(*, controller: str = "pd", seed: int = 0, cfg: SessionConfig | None = None,
                   real_config: Path | None = None, profiles: dict | None = None,
                   default_profile: str | None = None, track: str = "video", track_map: str | None = None):
    """S15i: `build(source, track=, video=, profile=, config=)` -> a new, not started `DriveSession` with the
    server's start-up options; the running profile (or config file) carries over to the new source. `video` is an
    id from `list_videos`; `track_map` (`--map`) stays on for video / real, and in the sim follows the track's map."""
    races = (cfg or SessionConfig()).races_dir

    def build(source: str, *, track: str | None = None, video: str | None = None, profile: str | None = None,
              config: str | None = None) -> DriveSession:
        trk = track or track0
        vpath = None
        if source == "video":
            vpath = video_path(video, races) if video else None
            if video and vpath is None:
                raise FileNotFoundError(f"no such video {video}")
        prof = profile if profiles and profile in profiles else None
        tmap = track_map
        if source == "sim" and track_map:
            tmap = trk if (MAPS_DIR / f"{trk}.yaml").is_file() else None
        s = build_session(source, track=trk, video=vpath, controller=controller, seed=seed, cfg=cfg,
                          real_config=real_config, config=None if prof else (Path(config) if config else None),
                          profile=prof, profiles=profiles, default_profile=default_profile, track_map=tmap)
        if source == "video":
            s.status.video = video or video_id(None)
        return s

    track0 = track
    return build


def _build(source: str, *, track: str, video: Path | None, controller: str, seed: int,
           cfg: SessionConfig | None, real_config: Path | None, config: Path | None) -> DriveSession:
    pipe = Pipeline(controller=controller, **controller_cfgs(config, controller))
    if source == "sim":
        from app.sim import track_gen
        from app.sim.noise_model import NoiseModel
        from app.sim.sim_car import SimCar
        from app.sim.vehicle import CarParams, car_yaml_path
        from app.training.benchmark import noise_path

        rng = np.random.default_rng(seed)

        def track_car(name: str):
            """S15i: the real boards (x_home, x_board2, x_friend) run the real micro car as it drove the home board
            (car_real_board.yaml + noise_real.yaml, its own latency), x_pink as it drove the pink board
            (car_real_pink.yaml); every other track the big default car."""
            prof = track_gen.BOARD_CAR.get(name, "real_board") if name in track_gen.REAL_BOARDS else "default"
            car_p = CarParams.from_yaml(car_yaml_path(prof))
            if prof == "default":
                car_p = replace(car_p, latency_s=0.1)
            trk = track_gen.get_track(name, lane_w=car_p.lane_w_m)
            c = SimCar(trk, car_p, rng=rng, noise_model=NoiseModel.load(noise_path(prof)), fps=25.0,
                       proc_s="measured", duration_s=24 * 3600.0, texture_seed=seed)
            c.car_profile = prof
            if s_box:
                s_box[0].status.max_steer_deg = car_p.max_steer_deg   # the running car's lock
            return c
        s_box: list = []
        car = track_car(track)
        s = DriveSession(car, pipe, cfg, make_car=lambda: track_car(s.status.track or track),
                         truth=lambda: _sim_truth(s.car), lap_count=lambda: s.car.ref.laps)
        s_box.append(s)
        s.status.max_steer_deg = car.car.max_steer_deg  # the sim car's lock; no saturation extension
        s.status.track = track
        s.track_names = SIM_TRACKS if track in SIM_TRACKS else SIM_TRACKS + (track,)
        s.make_track_car = track_car                    # S15f: the page's sim track picker
        s.make_track_progress = lambda name: (map_progress("sim", name, s)
                                              if (MAPS_DIR / f"{name}.yaml").is_file() else None)
        s.pose = lambda: _sim_pose(s.car)
        return s
    if source == "video":
        path = video or Path("data/raw/sample_fpv.mp4")
        return DriveSession(VideoFileCar(path), pipe, cfg, make_car=lambda: VideoFileCar(path))
    if source == "real":
        from app.real.config import RealCarConfig
        from app.real.real_car import RealCar

        car = RealCar(RealCarConfig.from_yaml(real_config) if real_config else None)
        cfg = replace(cfg or SessionConfig(), realtime=False)   # frames arrive in real time: never pace them
        return DriveSession(car, pipe, cfg, truth=car.stats)
    raise ValueError(source)


def real_steer_hud(real_config: Path | None = None) -> tuple[float, float | None]:
    """S15b HUD values for the real car (and its recorded videos): the front-wheel angle at wheel 0 / 100
    (sysid, `car_real.yaml`, 18.7 deg per S13r) and the knee of the CH1 saturation extension (S13s / S14q,
    `real_car.yaml`; None when neither side saturates past its max)."""
    from app.real.config import RealCarConfig
    from app.sim.vehicle import CAR_REAL_YAML, CarParams
    m = (RealCarConfig.from_yaml(real_config) if real_config else RealCarConfig.from_yaml()).mapping
    ext = m.steer_right_sat > m.steer_right_max or m.steer_left_sat > m.steer_left_max
    return CarParams.from_yaml(CAR_REAL_YAML).max_steer_deg, (m.steer_ext_knee if ext else None)


def map_progress(source: str, name: str, s: DriveSession):
    """S13m: the mini-map / lap count of map `name` (tracks/<name>.yaml). Sim: from `Referee` truth; video /
    real car: estimated from the commands (`CommandLocaliser`, the board car model car_real_board.yaml)."""
    from app.maps.progress import MapProgress
    from app.maps.track_map import TrackMap
    tmap = TrackMap.load(name)
    if source == "sim":
        return MapProgress.for_sim(tmap, lambda: s.car)
    from app.sim.vehicle import CAR_BOARD_YAML, CarParams
    return MapProgress.for_commands(tmap, CarParams.from_yaml(CAR_BOARD_YAML))


def _sim_pose(car) -> dict:
    """S15f mini-map dot: the sim car's true position (m) and heading (rad, CCW from +x)."""
    v = car.veh
    return {"x": round(float(v.x), 3), "y": round(float(v.y), 3), "psi": round(float(v.psi), 3)}


def _sim_truth(car) -> dict:
    t = car.truth()
    return {"sim_cte_cm": round(100 * t["sim_cte_m"], 1), "sim_v_mps": round(t["sim_v_mps"], 2),
            "sim_exits": t["sim_exits"], "sim_laps": t["sim_laps"]}


def lan_address() -> str | None:
    """This laptop's address on the network it uses now, for a phone on the same network (None = no network).
    `connect` on a UDP socket only picks the outgoing interface; nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            ip = s.getsockname()[0]
        except OSError:
            return None
    return None if ip.startswith(("127.", "0.")) else ip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=("sim", "video", "real"), default="sim",
                    help="real = the car over its WiFi (laptop already joined the car AP)")
    ap.add_argument("--real-config", type=Path, help="real_car.yaml override (default app/real/config)")
    ap.add_argument("--track", default="video")
    ap.add_argument("--video", type=Path)
    ap.add_argument("--controller", choices=("pd", "pp"), default="pd")
    ap.add_argument("--config", type=Path, help="tuned controller file, e.g. app/control/config/tuned_real_comp.yaml")
    ap.add_argument("--profile", help="start on this profile of --profiles (S15d; overrides --config)")
    ap.add_argument("--profiles", type=Path, help="profile index (default app/control/config/profiles.yaml)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--map", help="S13m: track map name in tracks/ (mini-map, progress, lap count); sim: "
                                  "use the --track's map, e.g. --track x_home --map x_home")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-client-watchdog", action="store_true",
                    help="do not kill when the phone goes silent (laptop-only use)")
    ap.add_argument("--race-client-watchdog", action="store_true",
                    help="a silent phone also kills a running race (default: manual driving only)")
    a = ap.parse_args()
    cfg = SessionConfig(require_client=not a.no_client_watchdog, race_client_kill=a.race_client_watchdog)
    from app.control.profiles import load_profiles
    profiles, default = load_profiles(a.profiles)
    if a.profile and a.profile not in profiles:
        ap.error(f"unknown profile {a.profile}; known: {', '.join(profiles)}")
    first = build_session(a.source, track=a.track, video=a.video, controller=a.controller, seed=a.seed,
                          cfg=cfg, real_config=a.real_config, config=a.config, profile=a.profile,
                          profiles=profiles, default_profile=default, track_map=a.map).start()
    if a.source == "video":
        first.status.video = video_id(a.video)
    # S15i: the page's source picker builds the next session with the same start-up options
    session = SourceSwitch(first, source_builder(controller=a.controller, seed=a.seed, cfg=cfg,
                                                 real_config=a.real_config, profiles=profiles,
                                                 default_profile=default, track=a.track, track_map=a.map))
    print(f"profile: {session.status.profile}  (picker: {', '.join(profiles)})", flush=True)
    local_kill_thread(session)
    print(f"web app on http://localhost:{a.port}  (console: k/space/Enter = kill, a = arm)", flush=True)
    ip = lan_address() if a.host == "0.0.0.0" else None
    if ip:
        print(f"phone on the same network: http://{ip}:{a.port}", flush=True)
    import uvicorn
    try:
        uvicorn.run(create_app(session), host=a.host, port=a.port, log_level="warning")
    finally:
        session.close()


if __name__ == "__main__":
    main()
