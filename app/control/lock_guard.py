"""Lock guard (S14y14 latch v3): keep the full RIGHT lock through a false release in the middle of a U-turn.

Pink board, new car (right lock R 11 cm, the U's corners R 5-8 cm): trusted frames mid-U read the U's short middle, e_far
collapses within 2-3 frames (1.31 -> 0.58 -> -0.01) and the PD lets the wheel go; the lock comes back too late for the second
corner. Two earlier latches held EVERY lock until a release rule fired, which delayed ordinary bend exits. This one leaves the
PD alone and steps in only when, on a trusted frame that asks for less than full right lock, ALL hold:
- the wheel was at full right lock at most `lg_lock_s` ago;
- the heading turned since that lock began (estimated from the commands) is `lg_turn_min`..`lg_turn_max` deg;
- e_far < `lg_ef`, and it fell by >= `lg_drop` from its highest value in the last `lg_win_s` (a real exit falls gradually);
- e_far > -`lg_out_ef` (not a clear read of a left bend).
Then the wheel stays at full right until the estimated turn reaches `lg_turn_end`, or 2 trusted frames read e_far <= -`lg_out_ef`
(untrusted frames between them do not start the count over; one such read alone was a misread, 171110 f1335), or the tracker / the
confidence stops the car. No time limit: one short enough to matter (<= 0.7 s) lets go inside 135411 E3 / E4.

The turn cannot be the trigger by itself: false releases come at 25-86 deg, ordinary right bends end at 30-85 deg.
"""
from __future__ import annotations

import math
from collections import deque

SUBSTEP_S = 0.01
TURN_GAP_S = 1.0     # this long without a full right lock: the next lock starts a new turn


class HeadingEstimator:
    """Heading (deg, + right) from the commands sent, on the car's nominal model (as app/sim/vehicle.py: per-side lock, speed
    lost at lock, slow speed-up and coasting). Not `CommandHistory`: its model is one symmetric lock without the speed loss."""

    def __init__(self, car):
        self.car = car
        self.reset()

    def reset(self) -> None:
        self.th = 0.0
        self._d = self._v = 0.0
        self._t: float | None = None
        self._q: deque[tuple[float, float, float]] = deque()
        self._target = (0.0, 0.0)

    def push(self, t: float, wheel: float, speed: float) -> None:
        self._q.append((t, wheel, speed))

    def at(self, t: float) -> float:
        """Heading now: a command acts `latency_s` after it was sent."""
        p = self.car
        if self._t is None:
            self._t = t
        while self._t < t - 1e-9:
            while self._q and self._q[0][0] + p.latency_s <= self._t + 1e-9:
                _, w, s = self._q.popleft()
                self._target = (p.steer_rad(w), p.speed_mps(s))
            dt = min(SUBSTEP_S, t - self._t)
            target, v_t = self._target
            rate = math.radians(p.steer_rate_dps) * dt
            self._d += min(max(target - self._d, -rate), rate)
            full = math.radians((p.max_steer_right_deg if self._d > 0 else p.max_steer_left_deg) or p.max_steer_deg)
            stop = v_t <= 0.0
            v_t *= 1.0 - p.lock_speed_loss * min(abs(self._d) / full, 1.0) ** 2
            if v_t > self._v:
                self._v += min((v_t - self._v) * dt / max(p.tau_v_s, dt), p.a_max * dt)
            else:
                self._v = max(v_t, self._v - (p.a_stop if p.a_stop and stop else p.a_coast) * dt)
            self.th += math.degrees(self._v * math.tan(self._d) / p.wheelbase_m * dt)
            self._t += dt
        return self.th


class LockGuard:
    def __init__(self, cfg, car):
        """`cfg`: PDImageConfig (the lg_* keys); `car`: CarParams of the car that drives."""
        self.cfg, self.heading = cfg, HeadingEstimator(car)
        self.reset()

    def reset(self) -> None:
        """Forget the turn; the heading estimate goes on (`heading.reset` when the car was moved)."""
        self.on = False
        self.turned = 0.0                       # deg since the current right lock began
        self._th0: float | None = None
        self._lock_t = 0.0
        self._out = 0
        self._far: deque[tuple[float, float]] = deque()

    def step(self, wheel: float, e_far: float, conf: float, mode: str, t: float) -> float:
        """The PD's wheel, or full right while the guard is on. `mode`: the edge tracker's (pass / grace / hold / stop)."""
        c = self.cfg
        th = self.heading.at(t)
        full = 50.0 + c.max_wheel_deflection
        at_lock = wheel >= full - 1e-6
        if mode == "stop" or conf <= c.conf_stop or (not self.on and wheel <= 100.0 - full + 1e-6):
            self.reset()
            return wheel
        if self._th0 is not None and not self.on and not at_lock and t - self._lock_t > TURN_GAP_S:
            self._th0 = None
        if at_lock:
            if self._th0 is None:
                self._th0 = th
            self._lock_t = t
        self.turned = th - self._th0 if self._th0 is not None else 0.0
        trusted = conf >= c.conf_full
        if self.on:
            if trusted:
                self._out = self._out + 1 if e_far <= -c.lg_out_ef else 0
            if self.turned >= c.lg_turn_end or self._out >= 2:
                self.on = False
                self._far.clear()
            else:
                self._lock_t = t
        elif self._th0 is not None and not at_lock and trusted and self._collapsed(e_far, t):
            self.on, self._lock_t, self._out = True, t, 0
        if mode == "hold":
            self._far.clear()                   # the hold's e_far is a constant, not a read
        else:
            self._far.append((t, e_far))
        return full if self.on else wheel

    def _collapsed(self, e_far: float, t: float) -> bool:
        c = self.cfg
        while self._far and t - self._far[0][0] > c.lg_win_s:
            self._far.popleft()
        return (bool(self._far) and c.lg_turn_min <= self.turned <= c.lg_turn_max and t - self._lock_t <= c.lg_lock_s
                and -c.lg_out_ef < e_far < c.lg_ef and max(e for _, e in self._far) - e_far >= c.lg_drop)
