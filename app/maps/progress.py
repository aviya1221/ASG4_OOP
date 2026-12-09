"""Progress along a map, lap count / lap times, and a command-only localiser (card S13m).

`LapTracker` turns a position along the centre line (s, metres, from any source) into what the overlay and
debug.csv show: completed laps, s in the current lap, progress 0..1, current / last / best lap time. Rules:
- every run starts at the map's start line (s = 0, the operator places the car there);
- a lap = s passes the start again going forward (driving backwards unwinds it, as in the sim `Referee`);
- an exit voids the lap it happens in (race rule): the lap still counts as driven, but its time is shown
  as void and never becomes the best; `last_valid_s` = the last s held before the exit (the operator puts
  the car back there).

`CommandLocaliser` estimates s on the real car, which sends no odometry or IMU data: dead reckoning from the
commands sent (speed % -> m/s and wheel % -> curvature through the car's sysid model, `CarParams`, with its
latency and speed lag), corrected by matching the curvature the car was steered along over the last
`window_m` against the map's centre-line curvature (a bend shifts the estimate onto the bend it is in).
The sim scores it against `Referee` truth (`app.tools.map_eval`). `turn_lag_m` 0.08 and `min_gain` 0.1 are the
sim's best (x_home, race_default, seeds 0-5, 2026-12-09); provisional until checked on real recordings.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import numpy as np

from app.maps.track_map import TrackMap
from app.sim.vehicle import CarParams


@dataclass
class LapState:
    laps: int = 0                       # completed laps (passes over the start line, forward)
    laps_valid: int = 0                 # of those, laps without an exit
    s_m: float = 0.0                    # s in the current lap, 0..length
    progress: float = 0.0               # s_m / length
    lap_t: float = 0.0                  # current lap time, s
    last_lap_s: float | None = None
    last_void: bool = False             # the last completed lap had an exit
    best_lap_s: float | None = None     # best valid lap
    void: bool = False                  # the current lap already has an exit
    exits: int = 0
    last_valid_s: float = 0.0

    def debug(self) -> dict:
        """debug.csv columns (never the graded telemetry.csv header)."""
        return {"lap": self.laps, "s_m": round(self.s_m, 3), "progress": round(self.progress, 4)}

    def hud(self) -> dict:
        return {"lap": self.laps + 1, "laps": self.laps, "laps_valid": self.laps_valid,
                "progress_pct": round(100 * self.progress, 1), "s_m": round(self.s_m, 2),
                "lap_t": round(self.lap_t, 2), "last_lap_s": self.last_lap_s, "last_void": self.last_void,
                "best_lap_s": self.best_lap_s, "lap_void": self.void}


class LapTracker:
    def __init__(self, length_m: float):
        self.L = float(length_m)
        self.reset()

    def reset(self) -> None:
        self.s_prev: float | None = None
        self.s_unw = 0.0
        self.t_lap0: float | None = None
        self.state = LapState()

    def update(self, t: float, s: float, exited: bool = False) -> LapState:
        """`s`: position on the centre line now (m, any value; taken mod length); `exited`: an exit
        happened since the last call (the s given is where the car is put back)."""
        st, L = self.state, self.L
        s = float(s) % L
        if self.t_lap0 is None:                     # first sample: the car stands at (or near) the start line
            self.t_lap0, self.s_prev = t, s
            self.s_unw = s if s <= L / 2 else s - L  # just behind the start line: not a lap yet
        else:
            self.s_unw += (s - self.s_prev + L / 2) % L - L / 2
            self.s_prev = s
        if exited:
            st.exits += 1
            st.void = True
        else:
            st.last_valid_s = s
        while self.s_unw >= (st.laps + 1) * L:
            st.laps += 1
            st.last_lap_s = round(t - self.t_lap0, 3)
            st.last_void = st.void
            if not st.void:
                st.laps_valid += 1
                if st.best_lap_s is None or st.last_lap_s < st.best_lap_s:
                    st.best_lap_s = st.last_lap_s
            st.void = False
            self.t_lap0 = t
        st.s_m = (self.s_unw - st.laps * L) % L if self.s_unw >= 0 else s
        st.progress = min(max(st.s_m / L, 0.0), 1.0)
        st.lap_t = t - self.t_lap0
        return st


class CommandLocaliser:
    """s on the map from the commands only (see the module doc). One `update` per sent command."""

    def __init__(self, tmap: TrackMap, car: CarParams, s0: float = 0.0, window_m: float = 1.0,
                 search_m: float = 0.30, every_m: float = 0.10, gain: float = 0.5, bin_m: float = 0.02,
                 map_smooth_m: float = 0.10, min_kappa_sd: float = 2.0, min_gain: float = 0.1,
                 turn_lag_m: float = 0.08):
        self.map, self.car = tmap, car
        self.window_m, self.search_m, self.every_m, self.gain = window_m, search_m, every_m, gain
        self.bin_m, self.min_kappa_sd, self.min_gain = bin_m, min_kappa_sd, min_gain
        self.turn_lag_m = turn_lag_m              # the car turns this far after the map's bend (reactive steering)
        self.k_max = 1.0 / car.r_min_m
        km = tmap.kappa_smooth(map_smooth_m)
        self.k_map = np.clip(km, -self.k_max, self.k_max)
        self.L = tmap.length
        self.fixes = 0                             # map corrections applied (whole run)
        self.reset(s0)

    def reset(self, s0: float = 0.0) -> None:
        """The car is (put) at s0 and standing (start line, or the last valid s after an exit)."""
        self.s = float(s0)                         # unwrapped estimate
        self.v = 0.0
        self.t: float | None = None
        self.cmds: deque[tuple[float, float, float]] = deque()
        self.applied = (50.0, 0.0)
        self.hist_s: deque[float] = deque()
        self.hist_k: deque[float] = deque()
        self.s_last_fix = self.s
        self.last_shift = 0.0

    @property
    def s_mod(self) -> float:
        return self.s % self.L

    def _kappa_cmd(self, wheel: float) -> float:
        # bicycle model: psi' = -v tan(delta) / L, + delta = right; map curvature + = left
        return -math.tan(self.car.steer_rad(wheel)) / self.car.wheelbase_m

    def update(self, t: float, wheel: float, speed: float) -> float:
        """Call once per frame with the command just sent at time t. Returns the s estimate (mod length)."""
        p = self.car
        if self.t is None:
            self.t = t
        dt = max(0.0, t - self.t)
        self.t = t
        while self.cmds and self.cmds[0][0] <= t:  # commands reach the car after its latency
            _, w, sp = self.cmds.popleft()
            self.applied = (w, sp)
        self.cmds.append((t + p.latency_s, float(wheel), float(speed)))
        w, sp = self.applied
        v_t = p.speed_mps(sp)
        if v_t > self.v:
            self.v += min((v_t - self.v) * dt / max(p.tau_v_s, 1e-3), p.a_max * dt) if dt > 0 else 0.0
        else:
            self.v = max(v_t, self.v - p.a_coast * dt)
        self.s += self.v * dt
        if self.v > 0.02:
            self.hist_s.append(self.s)
            self.hist_k.append(self._kappa_cmd(w))
            while self.hist_s and self.hist_s[0] < self.s - self.window_m:
                self.hist_s.popleft()
                self.hist_k.popleft()
        if self.s - self.s_last_fix >= self.every_m:
            self.s_last_fix = self.s
            self._fix()
        return self.s_mod

    def match(self) -> tuple[float, float, float] | None:
        """Best shift of the recent history onto the map: (shift m, error at the shift, error at 0)."""
        if len(self.hist_s) < 10 or self.hist_s[-1] - self.hist_s[0] < 0.6 * self.window_m:
            return None
        hs, hk = np.asarray(self.hist_s), np.asarray(self.hist_k)
        edges = np.arange(hs[0], hs[-1] + 1e-9, self.bin_m)
        if len(edges) < 6:
            return None
        idx = np.clip(np.searchsorted(edges, hs, side="right") - 1, 0, len(edges) - 1)
        cnt = np.bincount(idx, minlength=len(edges))
        ok = cnt > 0
        kb = np.bincount(idx, weights=hk, minlength=len(edges))[ok] / cnt[ok]
        sb = edges[ok] + self.bin_m / 2
        if np.std(kb) < self.min_kappa_sd:          # no bend in the window: nothing to lock onto
            return None
        shifts = np.arange(-self.search_m, self.search_m + 1e-9, 0.01)
        n = len(self.k_map)
        ii = (np.round((sb[None, :] + shifts[:, None] - self.turn_lag_m) / (self.L / n)).astype(int)) % n
        err = ((self.k_map[ii] - kb[None, :]) ** 2).mean(1)
        j = int(np.argmin(err))
        return float(shifts[j]), float(err[j]), float(err[len(shifts) // 2])

    def _fix(self) -> None:
        m = self.match()
        if m is None:
            return
        shift, e_best, e0 = m
        if e0 <= 0 or (e0 - e_best) / e0 < self.min_gain:
            return                                  # the shift does not explain the steering clearly better
        d = self.gain * shift
        self.s += d
        self.s_last_fix += d
        self.hist_s = deque(x + d for x in self.hist_s)
        self.fixes += 1
        self.last_shift = d


class MapProgress:
    """Map + lap tracker + a position source, one `step` per control frame (the web session's hook).

    `feed(t, wheel, speed) -> (s, exited)`: the sim reads `Referee` truth ("truth"); a real car / video runs
    a `CommandLocaliser` ("est"). `reset()` = a new run from the start line."""

    def __init__(self, tmap: TrackMap, feed, src: str, reset_feed=None):
        self.map, self.feed, self.src, self.reset_feed = tmap, feed, src, reset_feed
        self.laps = LapTracker(tmap.length)
        self.s = 0.0

    def reset(self) -> None:
        self.laps.reset()
        if self.reset_feed is not None:
            self.reset_feed()

    def step(self, t: float, wheel: float, speed: float) -> dict:
        s, exited = self.feed(t, wheel, speed)
        self.s = float(s)
        st = self.laps.update(t, self.s, exited)
        return {"map": self.map, "s": self.s, "lap": st.hud(), "src": self.src, "debug": st.debug()}

    @classmethod
    def for_sim(cls, tmap: TrackMap, get_car) -> "MapProgress":
        """`get_car()` -> the current SimCar (the session may rebuild it)."""
        seen = {"exits": None, "car": None}

        def feed(t, wheel, speed):
            car = get_car()
            ref = car.ref
            if seen["car"] is not car:
                seen["car"], seen["exits"] = car, ref.exits
            exited = ref.exits > seen["exits"]
            seen["exits"] = ref.exits
            return ref.s_prev, exited
        return cls(tmap, feed, "truth")

    @classmethod
    def for_commands(cls, tmap: TrackMap, car: CarParams, **kw) -> "MapProgress":
        loc = CommandLocaliser(tmap, car, **kw)
        p = cls(tmap, lambda t, w, sp: (loc.update(t, w, sp), False), "est", reset_feed=loc.reset)
        p.localiser = loc
        return p
