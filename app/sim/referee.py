"""Race referee: progress, laps, exits and CTE for one simulated run (bypass and full render).

Rules (card S6):
- exit = both front wheels or both rear wheels past an edge line (|offset| > lane width,
  same side; the local width where it varies along the track, S14e). The car is put back on
  the centre line at that point, stopped, and the run goes on, so `exits` counts every exit.
- lap = the car's track position passes the start again (the unwrapped position grows by
  one track length). Driving backwards unwinds it.
- `distance_to_first_exit` = odometer at the first exit, or the whole distance if none
  (censored).
Checked once per camera frame (the car moves < 0.4 m between frames).
"""
from __future__ import annotations

import numpy as np

from app.sim import track_gen
from app.sim.track_gen import Track
from app.sim.vehicle import Vehicle


def wheels_out(track: Track, veh: Vehicle, hint: int) -> bool:
    lats, W = track.lateral_many(veh.wheels(), hint, with_width=True)   # local lane width (S14e)

    def pair(a, b):
        return (lats[a] > W[a] and lats[b] > W[b]) or (lats[a] < -W[a] and lats[b] < -W[b])

    return pair(0, 1) or pair(2, 3)


class Referee:
    def __init__(self, track: Track, veh: Vehicle):
        self.track, self.veh = track, veh
        car = veh.p
        self.mid = car.wheelbase_m / 2
        # a wheel can only be past an edge line if the body centre is within this of it
        self.reach = float(np.hypot(self.mid, car.track_m / 2)) + 0.01
        self.hint, self.s_prev, _ = track.project(veh.point(self.mid))
        self.s_unwrapped, self.odo = 0.0, 0.0
        self.laps, self.lap_times, self.t_lap = 0, [], 0.0
        self.exits, self.first_exit_t, self.first_exit_d = 0, None, None
        self.ctes: list[float] = []
        self.cte = 0.0

    def update(self, moved: float) -> bool:
        """Call after the car moved `moved` metres since the last call. Returns True when the
        car left the road (it has then been put back on the centre line)."""
        tr, veh = self.track, self.veh
        self.odo += moved
        self.hint, s_now, cte = tr.project(veh.point(self.mid), self.hint, window=int(moved / track_gen.DS) + 8)
        ds = (s_now - self.s_prev + tr.length / 2) % tr.length - tr.length / 2
        self.s_unwrapped += ds
        self.s_prev = s_now
        self.cte = cte
        self.ctes.append(abs(cte))
        if self.s_unwrapped >= (self.laps + 1) * tr.length:
            self.laps += 1
            self.lap_times.append(round(veh.t - self.t_lap, 3))
            self.t_lap = veh.t
        if abs(cte) > tr.w_s[self.hint] - self.reach and wheels_out(tr, veh, self.hint):
            self.exits += 1
            if self.first_exit_t is None:
                self.first_exit_t, self.first_exit_d = round(veh.t, 3), self.odo
            xr, yr, pr = tr.pose_at(s_now - self.mid)
            veh.reset(xr, yr, pr)
            self.hint, self.s_prev, _ = tr.project(veh.point(self.mid))
            return True
        return False

    @property
    def distance_to_first_exit(self) -> float:
        return self.first_exit_d if self.first_exit_d is not None else self.odo

    def scores(self) -> dict:
        c = self.ctes
        return dict(distance_to_first_exit_m=round(self.distance_to_first_exit, 3),
                    distance_total_m=round(self.odo, 3), laps=self.laps, exits=self.exits,
                    first_exit_t=self.first_exit_t,
                    max_abs_cte=round(float(np.max(c)), 4) if c else 0.0,
                    mean_abs_cte=round(float(np.mean(c)), 4) if c else 0.0,
                    lap_times=list(self.lap_times))
