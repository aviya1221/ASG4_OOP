"""Tracked-edge fallback after the filter (S14p, paper mat only; off by default).

Phone video of the S hairpin (S13s, 2026-12-06): at the apex the road runs across the image,
no line is accepted (the filter holds), the held stale centre steers the wrong way on entry,
and after the hairpin a lone edge is given the wrong side from scratch (the board's inner edge
taken for a LEFT edge, so the car steers off the board). The inner edge itself is seen the whole
time, as one connected line component however it bends.

Priority per frame (decided with the user):
1. trusted frame (the filter accepted a strong detection: the centre line or both edges, and its
   confidence >= `conf_trust`; after a fallback, `trust_frames` of them in a row): pass the
   filter's state through and remember the edge it matched (the side with more matched points)
   and the turn direction;
2. otherwise, for at most `track_s` after the last trusted frame: follow THE SAME line,
   found again as the connected component (detector `_cc`) under last frame's edge pixels. The
   target is that edge moved `offset` lane widths along its ground normal toward the car (the car
   is on the road, so this is the road side; a lone line's side is never re-assigned from the
   type model while tracking);
3. edge not found: hold the turn direction (`hold_e` lane widths toward where the target last
   was) for at most `hold_s`;
4. then stop (confidence 0) until a trusted frame.

The output is a LaneState like the filter's, so PD reads it unchanged (x at its near / far rows).

S14q (drive 224945, both off by default): at a left corner the tracker followed the OUTER edge (more
points) and its target (edge + 0.5 lane widths) was the outer lane, so it steered right into a left
corner. `keep_offset`: the target keeps the trusted centre's ground distance from the remembered edge
(clipped to `offset_min`..`offset_max`), so the target continues the centre line the car was driving on
instead of jumping lanes; `prefer_inner`: remember the edge on the inside of the trusted centre's turn
when it has enough points (the inner edge stays in view through a corner; the outer one leaves it).

S14x hold grace (`hold_grace` frames, 0 = off): one rejected filter frame used to mean a full-lock hold plus
`trust_frames` trusted frames to leave it (most |d wheel| > 30 jumps), and block 164301 lap 3 held full left
on the straight just as the bend came into view (last trusted e_far -0.21): the car turned early and cut
inside. Now, while the last trusted centre's |e_far| < `grace_ef_max` lane widths (the bend not started),
the first `hold_grace` frames of a dropout keep that centre (mode `grace`, tier 2, confidence decaying from
`grace_conf` toward hold_conf), and one trusted frame ends it like a pass. With a larger last |e_far| (inside
the bend) the hold starts at once, as before; past the grace, today's hold.

S14o2 side votes (`flip_votes` frames, 0 = off): block 233935 (home board's other side), both exits at the end of
the S-middle U, where the lane turns from left to right. The detector read the right bend on most frames (tier 0,
e_far +0.4..+3.8 lane widths), but the filter rejected every other one, so neither `turn_confirm` (consecutive
trusted frames) nor `trust_frames` was ever met and the hold kept full LEFT lock for 1.5-2 s. Now a frame the
filter accepted (filter and detector tier 0, filter confidence >= `flip_conf`, not necessarily trusted) is a vote
for the side of its centre at far_row when |e_far| >= `flip_ef`; `flip_votes` votes for the other side within
`flip_window_s` (none for the current side after them) set `turn`, also during a hold (the held target moves with it).
A vote counts only after an accepted frame with |e_far| < `flip_ef` (the old bend seen ending): block 152920 f931-935
(the car facing the board's outer edge in a left corner) gave accepted right reads (e_far +2.2) straight after
-2.2, a jump, not a reversal; at 233935 the reads passed through -0.7..+0.3 first. No votes while stopped
(225805 f564-585: the car off the board after an exit, in the hand).

S14g reach guard (`reach_ef` / `reach_lat` lane widths, 0 = off): board #2 (S13t, 174552) has its road a few cm
from the board edge at two corners. Pointed a little outward the camera sees floor, and the filter accepts a lane out
on the floor side: bend X f536-538 re-locked during a full-left hold on a lone outer line (e_far +2.3, lat +1.0) ->
full right off the board; bend Y f1461-1462 accepted reads far right (e_far +1.7, lat +0.6) ended the grace / voted
the hold over to the right. A read on the side opposite `turn` whose centre is out there at BOTH rows (|e_far| >=
`reach_ef` and lat on the same side, |lat| >= `reach_lat`: the whole lane lies beside the car) is now not trusted
while the tracker is in a fallback (grace / track / hold; in pass it is followed as before, in stop it may re-lock)
and casts no vote: the hold goes on. Every such read on 11 recordings was a lane fitted onto floor / a foot / a chair
(dumps races/s14g/events_grid.jpg). A real bend coming into view has the near centre close (174552 f511: e_far -2.35,
lat -0.31) and a real reversal after over-rotating has it on the other side (233935 f1112: e_far +3.8, lat -0.75).

S14g2 grace side (`grace_side`, off by default): board #2 block 212528 bend X lap 3 (exit): at the left bend's turn-in
the last trusted centre read straight / slightly right at far_row (e_far +0.02, turn = left), and the S14x grace kept
that centre for 2 frames (f3250-3251, wheel 57 / 55 = right at a left bend). A grace whose last trusted far centre is on
the side opposite `turn` now steers straight ahead (target at the camera) instead: never the wrong way, and no
full-lock hold on a straight (the S14x early turn-in). The root cause there, the dash chain linking onto the far
outer line, is the detector's `dash_piece_guard` (ROADMAP S14g2).

S14g4 hold reach (`hold_reach_ef` / `hold_reach_lat`, 0 = off): board #2 in the university corridor (S14h block 1,
235216) bend Y every lap: the car faces past the board corner during a full-left hold and the floor's tile seams
beyond the board edge are fitted as a lane (dash chain on the seams): e_far +0.97..+1.11, lat +0.20..+0.34, below the
S14g reach thresholds, so 2 votes flipped `turn` right (f1561-1563) -> full right off the board. Colour does not
separate the floor there (the paper reads warm at start, so paper_guard's warm test is off; ring hue / V of real dashes
on warm-lit boards overlap). While the tracker HOLDS (not grace / track), the reach test uses these lower thresholds
instead: a read on the side opposite `turn` with |e_far| >= hold_reach_ef and lat on that same side, |lat| >=
hold_reach_lat, neither ends the hold nor votes, once the hold has lasted `hold_reach_s` (Y3: 0.8 s; a hold 2 frames
old on a stale side, 093559 f798, must still end on the real bend: e_far -1.1..-2.5, lat -0.34..-0.70). A real
reversal after over-rotating keeps lat on the hold side (233935 f1112: e_far +3.8, lat -0.75).

S14g6 side kept after a stop (`keep_side_after_stop`, off by default): board #2 block 113432 bend Y pass 2, a left hold
ran out (hold_s) -> STOP at the U entry, bend not done; the restart's lane was built on hand-drawn strokes on the paper
(lat +1.41, e_far +1.18), and 3 trusted frames (`turn_confirm`) set turn = right -> the next dropout held full right
4 s, off the board. Once the tracker has stopped, `turn` keeps the side of the hold that ended there: trusted frames
for the other side no longer change it (`_set_turn`), only the S14o2 flip vote does (an accepted |e_far| < flip_ef
read first, then `flip_votes` strong reads for the other side). A trusted frame for the kept side or a vote flip ends
it. It does not stop pass frames from steering along a false lane; it stops the long hold on the wrong side.

S14y9 off the board (`off_lat` lane widths, 0 = off): white board 225805 f580-640, the car stands on the floor beside the
board and reads the real lane on it, 1.9 lane widths to the left: trusted, so it restarted the hold over and over
(full lock toward the board's edge) where it should stop and stay stopped until it is put back. A read whose near
centre is >= `off_lat` away, on either side, now neither ends a fallback nor re-locks a stopped car, and casts no
vote; in pass it is followed as before.

S14y10 a lane twice as wide (`hold_width_ratio` x the stable lane width, 0 = off): pink board 111534 f1354, a left hold ended on the
NEIGHBOUR lane: the lane's own edge line passed as its centre line, lat -0.42 -> +1.19, filter width 296 -> 468 px, and the car drove
off the board. A read during a hold whose near centre is >= `hold_width_lat` on the side opposite `turn` and whose lane is wider than
that now neither ends the hold nor votes. `stable_width` = the median width of the last 60 trusted frames, those more than 25 % narrower
or 33 % wider than it left out (without that, a few seconds of wrong reads moved the median from 235 to 390 px); the detector's
`hold_start_votes` measures with it too. Such a hold still ends in a stop after `hold_s`; a stopped car may re-lock on that
lane, as with the reach guards.

S14y14 stale side (`stale_last_ef`, 0 = off): pink board, the right U after a left bend (U2 entry, 125648 f1740, 171110 f919): the far centre
crossed to the right on 2-3 trusted reads only (e_far +0.20 / +0.69, +0.22 / +0.39 with grace frames between), short of `turn_confirm` in a row and
under `flip_ef`, so the hold ran at full LEFT off the board. Only at the moment a hold would start: when the last trusted read lies on the side
opposite `turn` with |e_far| >= `stale_last_ef`, and at least 2 trusted reads of the last `stale_window_s` lie there with |e_far| >= `stale_first_ef`,
the hold starts on that side. Not within `stale_stop_s` after a STOP (135411 f450: the car just put back by hand). e_far here is the filter's own
centre (`raw_ef`), not PD's (after lat_comp / wide entry, debug.csv `e_far`). No right reads at all (171110 f401) = not caught.

S14y14 longer hold (`hold_ext_s`, 0 = off): pink board, second right U (U2): 5 holds ran out at `hold_s` 2.0 with the car still rolling and up
to ~0.6 s of turning left. A hold that runs out goes on to `hold_ext_s` only when all of these hold: its side is `hold_ext_side`; the last
trusted read lies on that side with |e_far| (`raw_ef`) >= `hold_ext_ef`; that side was taken at most `hold_ext_age_s` before that read, or
during the hold; no STOP within `hold_ext_stop_s` before it. "Full lock and a confirmed side" is not enough: every hold is at full lock, and the
wrong-side holds 125648 f1740 (an old side) and 135411 f375 (a false flip, then 7 reads) had a confirmed side too. PD's `hold_floor_s` must
be as long, or its speed drops under standstill at 2.0 s.

S14y14 start reads (`start_reads`, 0 = off): new pink track 203730, all 6 failures: `turn` was still the side of the last bend, the filter refused
the jump to the new side for the 3 grace frames, and the hold started at full lock on the old side; from there the reach guard refused the right
reads. The detector had seen the new side all along. Only at the moment a hold would start, from the detector's own reads (`det.state`, not the
filter) of the grace frames before it and of this frame: the hold starts on the side opposite `turn` when at least `start_reads` tier-0 reads lie
there with |e_far| >= `flip_ef`, no tier-0 read lies on the side of `turn`, and this frame's read (any tier) lies there too. The same for both
sides. The reach guard is unchanged: with the right side from the start it no longer refuses the right reads. A hold without a grace has one read
only = not caught. It replaces the stale-side rule (which counts trusted reads); both on = config error.

S14y14 weak side (`weak_ef`, 0 = off): new pink track, C1: any trusted |e_far| > 0.05 for `turn_confirm` frames sets `turn`, so small left offsets on
the long straight made it LEFT and the hold at the right corner started at full left (112930 f1128, 203730 f34 / f420 / f610 / f1123, 112618 f390 /
f1776). `turn` is still set as before, but its side is WEAK until WEAK_N trusted frames in a row show |e_far| >= `weak_ef` there, or a rule or vote
flip took it. Only when a hold starts on a weak side, from the detector's own reads (tier 0 or 1, |e_far| >= `flip_ef`) of its grace frames and of
this frame: (1) at least WEAK_N on the other side, WEAK_N more than on `turn`'s, and this frame's read there too: the hold starts on that side;
(2) at least WEAK_N there but also some on `turn`'s side (112930 f1127-1128: two stains on the board read as a dash chain to the left): no side is
known, the hold drives straight ahead (`undecided`) and the reads go on counting until one side leads by WEAK_N with this frame's read on it, or a
vote / a re-lock / hold_s ends it; (3) else as before. One read is not enough: single false reads turned good holds in the replays of 215836 f469
and 130923 f312. A hold on a strong side does not change (the S entry 203730 f715 / f937 = not caught). Not with the two rules above = config error.

S14y14 flip wait (`flip_wait_s`, 0 = off): two false flips in the middle of a right U (163157 f1395, 134126 f207: full left, off the board): the
detector had read the bend on the side of `turn` 0.13 / 0.17 s before, but only a read the filter accepts clears the votes, and it had rejected
those. A vote flip now waits while the detector's last tier-0 read with |e_far| >= `flip_ef` on `turn`'s side is at most `flip_wait_s` old,
accepted by the filter or not. The votes stay, so a real flip comes with the next vote after it; `turn_confirm` is unchanged.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, fields, replace
from pathlib import Path

import numpy as np
import yaml

from app.vision.lane_detector import Detection, LaneDetector, polyfit
from app.vision.lane_state import LaneState, describe_poly

TRACK, HOLD, STOP, PASS, GRACE = "track", "hold", "stop", "pass", "grace"
WEAK_N = 2                                                  # S14y14 weak_ef: frames / reads that make a side
READS_N = 64                                                # S14y14: trusted reads kept (> stale_window_s at any frame rate)
WIDTH_N, WIDTH_MIN_N, WIDTH_BAND = 60, 15, (0.75, 1.33)     # S14y10 stable_width: frames, fewest frames, kept / median


@dataclass(frozen=True)
class EdgeTrackConfig:
    enabled: bool = False
    conf_trust: float = 0.5     # filter confidence of a trusted frame (= PD's conf_full)
    trust_frames: int = 3       # consecutive trusted frames that end a fallback (one bad tier-0 frame at
                                #   the apex flipped the held turn, 192342 f915)
    min_edge_pts: int = 4       # matched scan-row points an edge needs to be remembered
    track_s: float = 2.0        # longest tracking since the last trusted frame
    offset: float = 0.5         # target: lane widths from the edge toward the road
    match_tol: float = 0.15     # component search window around last frame's edge, fraction of w(y)
    min_votes: int = 3          # edge pixels that must land on the component
    min_len: float = 0.6        # a tracked component spans at least this on the ground (lane widths): not a dash
    max_dist: float = 2.0       # nearest edge point at most this far from the camera (lane widths)
    tangent_r: float = 0.3      # neighbourhood radius for the edge tangent (lane widths)
    max_pts: int = 300          # ground points used per frame (subsampled)
    track_conf: float = 0.3     # confidence of a tracked state (PD governor; > conf_stop)
    hold_e: float = 1.5         # held turn: near error, lane widths (PD saturates: full lock)
    hold_s: float = 1.5         # longest hold after the last trusted / tracked frame
    hold_conf: float = 0.2
    keep_offset: bool = False   # S14q: target at the trusted centre's distance from the edge
    offset_min: float = 0.3     # lane widths, clip of that distance
    offset_max: float = 1.5
    prefer_inner: bool = False  # S14q: remember the edge on the inside of the turn
    turn_confirm: int = 1       # S14t: a changed turn side is taken only after this many consecutive
                                #   trusted frames show it (1 = at once, the pre-S14t behaviour)
    hold_grace: int = 0         # S14x: dropout frames that keep the last trusted centre (0 = off)
    grace_ef_max: float = 0.5   # ... only while that centre's |e_far| < this (lane widths at far_row)
    grace_conf: float = 0.45    # confidence of the first grace frame (< conf_trust: PD sees it untrusted)
    flip_votes: int = 0         # S14o2: accepted frames for the other side that flip `turn` (0 = off)
    flip_ef: float = 1.0        # ... a vote needs |e_far| >= this (lane widths at far_row)
    flip_conf: float = 0.3      # ... and filter confidence >= this (filter + detector tier 0)
    flip_window_s: float = 0.6  # ... all of them within this long
    reach_ef: float = 0.0       # S14g: an opposite-side read with |e_far| >= this (lane widths at far_row) ...
    reach_lat: float = 0.5      # ... and lat on the same side, |lat| >= this, neither ends a fallback nor votes
                                #   (reach_ef 0 = off)
    grace_side: bool = False    # S14g2: a grace whose last trusted far centre lies on the side opposite `turn`
                                #   steers straight ahead instead of keeping that centre (off = S14g)
    hold_reach_ef: float = 0.0  # S14g4: while holding, the reach test uses |e_far| >= this ... (0 = off)
    hold_reach_lat: float = 0.0  # ... and lat on the same side, |lat| >= this (floor seams past the board edge)
    hold_reach_s: float = 0.0   # ... only once the hold has lasted this long (s): a fresh hold can be on the wrong
                                #   side (093559 f798: a stale `turn` after a grace, the real bend read 2 frames later)
    off_lat: float = 0.0        # S14y9: a read with |lat| >= this (lane widths at near_row) = the car is off the
                                #   board: it neither ends a fallback / stop nor votes (0 = off)
    hold_width_ratio: float = 0.0  # S14y10: while holding, a read on the side opposite `turn` with |lat| >= hold_width_lat
    hold_width_lat: float = 0.8  # ... and a lane wider than this ratio x stable_width neither ends the hold nor votes
    keep_side_after_stop: bool = False  # S14g6: after a STOP only a flip vote changes `turn` (not turn_confirm)
    stale_last_ef: float = 0.0  # S14y14: a hold starts on the side opposite `turn` if the last trusted read lies there with
                                #   |e_far| >= this (lane widths at far_row, 0 = off) ...
    stale_first_ef: float = 0.1  # ... and >= 2 trusted reads there have |e_far| >= this ...
    stale_window_s: float = 0.3  # ... within this long before the hold ...
    stale_stop_s: float = 0.5   # ... and no STOP within this long
    hold_ext_s: float = 0.0     # S14y14: a hold that runs out at hold_s goes on to this (s after the last trusted / tracked
                                #   frame, 0 = off; PD's hold_floor_s must be as long) ...
    hold_ext_side: float = 0.0  # ... only to this side (+1 right, -1 left, 0 = both) ...
    hold_ext_ef: float = 1.4    # ... if the last trusted read lies there with |e_far| >= this (lane widths at far_row) ...
    hold_ext_age_s: float = 0.75  # ... the side was taken at most this long before that read (or during the hold) ...
    hold_ext_stop_s: float = 0.5  # ... and no STOP within this long before it
    start_reads: int = 0        # S14y14: a hold starts on the side opposite `turn` when at least this many raw detector reads (tier 0,
                                #   |e_far| >= flip_ef) of its grace frames and its first frame lie there and none on `turn`'s (0 = off)
    weak_ef: float = 0.0        # S14y14: `turn` is weak until 2 trusted frames in a row have |e_far| >= this on its side (lane widths at
                                #   far_row); a hold on a weak side goes by the detector's reads (module doc, 0 = off)
    flip_wait_s: float = 0.0    # S14y14: a vote flip waits while the detector's last strong tier-0 read (|e_far| >= flip_ef) on `turn`'s
                                #   side is at most this old (s, 0 = off)

    def __post_init__(self):
        if self.start_reads > 0 and self.stale_last_ef > 0:
            raise ValueError("edge_track: start_reads replaces stale_last_ef, set only one of them")
        if self.weak_ef > 0 and (self.start_reads > 0 or self.stale_last_ef > 0):
            raise ValueError("edge_track: weak_ef does not go with start_reads / stale_last_ef, set only one of them")

    @classmethod
    def from_yaml(cls, path: Path | str) -> "EdgeTrackConfig":
        """The `edge_track:` section of a controller file; defaults (off) if absent."""
        data = (yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}).get("edge_track") or {}
        names = {f.name: f.type for f in fields(cls)}
        unknown = set(data) - set(names)
        if unknown:
            raise ValueError(f"unknown edge_track config keys: {sorted(unknown)}")
        conv = {"bool": bool, "int": int, "float": float}
        return replace(cls(), **{k: conv.get(str(names[k]), float)(v) for k, v in data.items()})


class EdgeTracker:
    def __init__(self, detector: LaneDetector, cfg: EdgeTrackConfig | None = None):
        self.det = detector
        self.dc = detector.cfg
        self.cfg = cfg or EdgeTrackConfig()
        self.reset()

    def reset(self) -> None:
        self.mode = PASS
        self.switched = False
        self.edge: np.ndarray | None = None   # (n, 2) image y, x of the edge last seen
        self.turn = 0.0                        # +1 right / -1 left: where the target last was
        self.t_seen: float | None = None       # last trusted or tracked frame
        self.t_trusted: float | None = None
        self.n_trusted = 0                     # consecutive trusted frames
        self.target: np.ndarray | None = None  # (n, 2) image y, x of the last target (debug)
        self.fwd: np.ndarray | None = None     # ground unit vector: the way along the edge the car drives
        self.offset = self.cfg.offset          # target distance from the edge (lane widths)
        self._new_turn = 0.0                   # S14t: a turn side seen but not yet confirmed
        self._new_turn_n = 0
        self.last_poly: np.ndarray | None = None  # S14x: last trusted centre and its e_far (lane widths)
        self.last_ef = 0.0
        self.n_lost = 0                        # consecutive untrusted frames
        self._votes: list[float] = []          # S14o2: times of votes for the side opposite `turn`
        self._mid = False                      # S14o2: an accepted frame with |e_far| < flip_ef since the last
                                               #   strong read for the current side
        self._vote_turn = 0.0                  # S14o2: the side the votes / _mid were counted against
        self.flipped = False                   # S14o2: a vote flip set `turn` this frame (debug)
        self.out_of_reach = False              # S14g: this frame's read was dropped by reach_ef (debug)
        self.t_hold: float | None = None       # S14g4: when the current hold started
        self.kept_side = 0.0                   # S14g6: the hold side kept since a STOP (0 = none)
        self._reads: deque = deque(maxlen=READS_N)    # S14y14: (t, e_far) of the last trusted frames
        self._t_stop: float | None = None      # S14y14: last frame in STOP
        self.stale_flip = False                # S14y14: the stale-side rule set `turn` this frame (debug)
        self._t_turn: float | None = None      # S14y14: when `turn` last changed
        self._raw: list[tuple[float | None, int]] = []    # S14y14: detector (e_far, tier) of the running grace's frames
        self.start_flip = False                # S14y14: the start-reads rule set `turn` this frame (debug)
        self.weak = True                       # S14y14: `turn` rests on small offsets only (weak_ef)
        self._raw_hold: list[tuple[float | None, int]] = []   # S14y14: _raw and the reads of the hold so far (weak_ef)
        self._n_strong = 0                     # S14y14: trusted frames in a row with |e_far| >= weak_ef on `turn`'s side
        self.undecided = False                 # S14y14: this hold knows no side: straight ahead
        self.weak_flip = False                 # S14y14: the weak-side rule set `turn` this frame (debug)
        self.extended = False                  # S14y14: this frame's hold is past hold_s (hold_ext_s, debug)
        self._t_strong: dict[float, float] = {}    # S14y14: side -> time of the detector's last strong tier-0 read there (flip_wait_s)
        self.flip_waits = False                # S14y14: a vote flip was held back this frame (debug)
        self._widths: deque = deque(maxlen=WIDTH_N)   # S14y10: lane widths at near_row (px) of trusted frames

    def _set_turn(self, sign: float) -> None:
        """S14t (drive 225805 f514 / f1487): a re-lock after 3 trusted frames read the far leg (centre to
        the right inside a left corner), took turn = right, and the next dropout held full right. A new
        side now has to show on `turn_confirm` consecutive trusted frames; a dropout clears it."""
        if self.kept_side != 0.0:              # S14g6: after a stop only a vote may change the side
            if sign != self.kept_side:
                self._new_turn_n = 0
                return
            self.kept_side = 0.0               # the kept side read again: back to normal
        if self.turn == 0.0 or sign == self.turn or self.cfg.turn_confirm <= 1:
            self.turn, self._new_turn_n = sign, 0
            return
        self._new_turn_n = self._new_turn_n + 1 if sign == self._new_turn else 1
        self._new_turn = sign
        if self._new_turn_n >= self.cfg.turn_confirm:
            self.turn, self._new_turn_n = sign, 0

    @property
    def stable_width(self) -> float | None:
        """S14y10: median lane width at near_row (px) over the last trusted frames; None before WIDTH_MIN_N of them."""
        return float(np.median(self._widths)) if len(self._widths) >= WIDTH_MIN_N else None

    # ---------- public ----------
    def step(self, det: Detection, state: LaneState | None, t: float, width: float) -> LaneState | None:
        """`state`: the filter's output this frame; `width`: the filter's lane width at near_row (px).
        `switched` is set when the mode (pass / track / hold / stop) changed this frame: the error
        jumps there, so the pipeline resets PD's derivative."""
        before, side = self.mode, self.turn
        self.stale_flip = self.extended = self.start_flip = self.weak_flip = self.flip_waits = False
        out = self._step(det, state, t, width)
        if self.turn != side:
            self._t_turn = t
        self._strength(self.turn != side)
        if self.mode == STOP:
            self._t_stop = t
        if self.mode == GRACE:
            self._raw.append(self._raw_read(det, width))
        else:
            self._raw = []
        self.switched = self.mode != before
        return out

    def _step(self, det: Detection, state: LaneState | None, t: float, width: float) -> LaneState | None:
        c = self.cfg
        if not c.enabled or self.det._last_polarity != "dark_on_light" or width <= 0:
            self.mode = PASS
            return state
        self.out_of_reach = self._beyond_reach(state, width, t)
        off = c.off_lat > 0 and state is not None and abs(state.lateral_err) >= c.off_lat and self.mode != PASS
        trusted = (self._trusted(det, state) and not off
                   and not (self.out_of_reach and self.mode not in (PASS, STOP)))
        self.out_of_reach = self.out_of_reach or off          # no vote either
        self.n_trusted = self.n_trusted + 1 if trusted else 0
        self.flipped = False
        if c.flip_wait_s > 0:
            ef, tier = self._raw_read(det, width)
            if ef is not None and tier == 0 and abs(ef) >= c.flip_ef:
                self._t_strong[float(np.sign(ef))] = t
        if c.flip_votes > 0:
            self._vote(det, state, t, width)
        if self.n_trusted == 0:
            self._new_turn_n = 0                # an unconfirmed new side does not survive a dropout
        self.n_lost = 0 if self.n_trusted else self.n_lost + 1
        if self.n_trusted >= (1 if self.mode in (PASS, GRACE) else c.trust_frames):
            self.t_trusted = self.t_seen = t
            self._remember(det, state, width)
            self._reads.append((t, self.last_ef))
            self.mode = PASS
            w, w0 = det.state.lane_width, self.stable_width
            if w0 is None or WIDTH_BAND[0] <= w / w0 <= WIDTH_BAND[1]:
                self._widths.append(w)
            return state
        if self.t_trusted is None:              # never trusted yet: nothing to follow
            self.mode = PASS
            return state
        if (self.mode in (PASS, GRACE) and self.n_lost <= c.hold_grace and self.last_poly is not None
                and abs(self.last_ef) < c.grace_ef_max):
            self.mode = GRACE
            k = (self.n_lost - 1) / max(c.hold_grace, 1)
            conf = c.grace_conf + k * (c.hold_conf - c.grace_conf)
            if c.grace_side and self.turn != 0.0 and np.sign(self.last_ef) == -self.turn:
                return self._const_state(t, self.dc.cam_x, width, conf, 2)   # S14g2: straight, not the wrong side
            return self._state(t, self.last_poly, width, conf, 2)
        if self.edge is not None and t - self.t_trusted <= c.track_s:
            out = self._track(t, width)
            if out is not None:
                self.t_seen = t
                self.mode = TRACK
                return out
        self.edge = None                        # lost: never pick a line up again from scratch
        self.extended = self._extend(t)
        if self.turn != 0.0 and (t - self.t_seen <= c.hold_s or self.extended):
            if self.mode != HOLD:
                self.t_hold = t
                self._stale_side(t)
                self._start_side(det, width)
            self._weak_side(det, width)
            self.mode = HOLD
            aim = 0.0 if self.undecided else self.turn
            return self._const_state(t, self.dc.cam_x + aim * c.hold_e * width, width, c.hold_conf, 3)
        self.mode = STOP
        if c.keep_side_after_stop and self.turn != 0.0:
            self.kept_side = self.turn
        return self._const_state(t, self.dc.cam_x, width, 0.0, 3)

    def _vote(self, det: Detection, state: LaneState | None, t: float, width: float) -> None:
        """S14o2: an accepted frame votes for the side of its far centre; enough votes for the other side
        within flip_window_s flip `turn` (see the module doc)."""
        c, ds = self.cfg, det.state
        if self.mode == STOP:                     # stopped (lost for > hold_s, e.g. picked up): no lane to follow
            self._votes, self._mid = [], False
            return
        if (self.turn == 0.0 or state is None or state.fallback_tier != 0 or state.confidence < c.flip_conf
                or ds is None or ds.fallback_tier != 0):
            return
        if self.turn != self._vote_turn:          # the side changed (any way): start over
            self._votes, self._mid, self._vote_turn = [], False, self.turn
        ef = (state.center_x(self.dc.far_row) - self.dc.cam_x) / max(width * self._far_scale(), 1.0)
        if self.out_of_reach:                     # S14g: a lane out on the floor side is no vote
            return
        if abs(ef) < c.flip_ef:
            self._mid = True
            return
        if np.sign(ef) == self.turn:
            self._votes, self._mid = [], False
            return
        if not self._mid:
            return
        self._votes = [v for v in self._votes if t - v <= c.flip_window_s] + [t]
        if len(self._votes) >= c.flip_votes:
            t_strong = self._t_strong.get(self.turn)
            if c.flip_wait_s > 0 and t_strong is not None and t - t_strong <= c.flip_wait_s:
                self.flip_waits = True         # S14y14: the detector still read this bend a moment ago
                return
            self.turn, self._votes, self._new_turn_n, self.flipped = float(np.sign(ef)), [], 0, True
            self.kept_side = 0.0
            self._mid, self._vote_turn = False, self.turn

    def _stale_side(self, t: float) -> None:
        """S14y14: a hold starts now; take the other side if the last trusted reads already lie there (see the module doc)."""
        c = self.cfg
        if c.stale_last_ef <= 0 or self.kept_side != 0.0 or not self._reads:
            return
        if self._t_stop is not None and t - self._t_stop <= c.stale_stop_s:
            return
        new = [-self.turn * ef for tr, ef in self._reads if t - tr <= c.stale_window_s]     # + = opposite `turn`
        if new and new[-1] >= c.stale_last_ef and sum(e >= c.stale_first_ef for e in new) >= 2:
            self.turn, self.stale_flip = -self.turn, True
            self._votes, self._new_turn_n, self._mid, self._vote_turn = [], 0, False, self.turn

    def _raw_read(self, det: Detection, width: float) -> tuple[float | None, int]:
        ds = det.state
        return self.raw_ef(ds, width), 3 if ds is None else ds.fallback_tier

    def _start_side(self, det: Detection, width: float) -> None:
        """S14y14: a hold starts now; take the other side if the detector's reads since the last trusted frame lie there (module doc)."""
        c = self.cfg
        if c.start_reads <= 0 or self.kept_side != 0.0:
            return
        now = self._raw_read(det, width)
        if now[0] is None or now[0] * self.turn >= 0:
            return
        new = [-self.turn * ef for ef, tier in self._raw + [now] if ef is not None and tier == 0]     # + = opposite `turn`
        if sum(e >= c.flip_ef for e in new) >= c.start_reads and min(new) >= 0:
            self.turn, self.start_flip = -self.turn, True
            self._votes, self._new_turn_n, self._mid, self._vote_turn = [], 0, False, self.turn

    def _strength(self, changed: bool) -> None:
        """S14y14 weak_ef, after each frame: is `turn` a bend's side, or only small offsets (module doc)?"""
        c = self.cfg
        if c.weak_ef <= 0:
            return
        if changed:
            self.weak = not (self.flipped or self.weak_flip)
            self._n_strong = 0
        strong = self.mode == PASS and self.n_trusted > 0 and self.last_ef * self.turn >= c.weak_ef
        self._n_strong = self._n_strong + 1 if strong else 0
        if self._n_strong >= WEAK_N:
            self.weak = False
        if self.mode != HOLD or self.flipped:
            self.undecided = False

    def _weak_side(self, det: Detection, width: float) -> None:
        """S14y14 weak_ef: a hold starts on a weak side, or runs without a side: go by the detector's reads (module doc)."""
        c = self.cfg
        starts = self.mode != HOLD
        if self.flipped:                       # the votes decided on this very frame
            self.undecided = False
        if c.weak_ef <= 0 or self.kept_side != 0.0 or not (self.weak if starts else self.undecided):
            return
        now = self._raw_read(det, width)
        self._raw_hold = (self._raw if starts else self._raw_hold) + [now]
        side = [0 if ef is None or tier > 1 or abs(ef) < c.flip_ef else int(np.sign(ef) * self.turn) for ef, tier in self._raw_hold]
        same, other = side.count(1), side.count(-1)
        if other - same >= WEAK_N and side[-1] == -1:
            self.turn, self.weak_flip, self.undecided = -self.turn, True, False
            self._votes, self._new_turn_n, self._mid, self._vote_turn = [], 0, False, self.turn
        elif starts:
            self.undecided = other >= WEAK_N and same > 0
        elif same - other >= WEAK_N and side[-1] == 1:
            self.undecided = False

    def _extend(self, t: float) -> bool:
        """S14y14: the running hold is past hold_s but may go on to hold_ext_s (see the module doc)."""
        c = self.cfg
        if self.mode != HOLD or self.turn == 0.0 or not c.hold_s < t - self.t_seen <= c.hold_ext_s:
            return False
        if c.hold_ext_side != 0.0 and self.turn != np.sign(c.hold_ext_side):
            return False
        t_turn = t if self.flipped else self._t_turn      # a vote on this very frame: step() stamps it only afterwards
        if self.last_ef * self.turn < c.hold_ext_ef or t_turn is None:
            return False
        if self._t_stop is not None and self.t_trusted - self._t_stop <= c.hold_ext_stop_s:
            return False
        return self.t_trusted - t_turn <= c.hold_ext_age_s

    def raw_ef(self, state: LaneState | None, width: float) -> float | None:
        """A lane state's own far centre: offset from the camera in lane widths at far_row (+ = right), no PD prediction."""
        if state is None or width <= 0:
            return None
        return (state.center_x(self.dc.far_row) - self.dc.cam_x) / max(width * self._far_scale(), 1.0)

    def _beyond_reach(self, state: LaneState | None, width: float, t: float | None = None) -> bool:
        """S14g: the filter's lane lies on the side opposite `turn` at both rows: |e_far| >= reach_ef and the near
        lateral error on that side too, >= reach_lat (lane widths)."""
        c = self.cfg
        if c.hold_width_ratio > 0 and self.mode == HOLD and state is not None:      # S14y10
            w0 = self.stable_width
            if w0 is not None and state.lateral_err * self.turn <= -c.hold_width_lat and width > c.hold_width_ratio * w0:
                return True
        r_ef, r_lat = c.reach_ef, c.reach_lat
        if (c.hold_reach_ef > 0 and self.mode == HOLD and self.t_hold is not None
                and (t is None or t - self.t_hold >= c.hold_reach_s)):   # S14g4: lower thresholds in a held hold
            r_ef, r_lat = c.hold_reach_ef, c.hold_reach_lat
        if r_ef <= 0 or state is None or self.turn == 0.0:
            return False
        ef = (state.center_x(self.dc.far_row) - self.dc.cam_x) / max(width * self._far_scale(), 1.0)
        lat = state.lateral_err
        return bool(np.sign(ef) == -self.turn and abs(ef) >= r_ef
                    and np.sign(lat) == np.sign(ef) and abs(lat) >= r_lat)

    # ---------- trusted frames ----------
    def _trusted(self, det: Detection, state: LaneState | None) -> bool:
        ds = det.state
        return (state is not None and state.fallback_tier != 3 and state.confidence >= self.cfg.conf_trust
                and ds is not None and (ds.fallback_tier == 0 or (ds.visible[0] and ds.visible[2])))

    def _remember(self, det: Detection, state: LaneState, width: float) -> None:
        c = self.cfg
        left, right = det.line_pts[0], det.line_pts[2]
        pts = left if len(left) >= len(right) else right
        e_far = state.center_x(self.dc.far_row) - self.dc.cam_x
        self.last_poly = np.asarray(state.center_poly, float).copy()
        self.last_ef = e_far / max(width * self._far_scale(), 1.0)
        if c.prefer_inner and abs(e_far) > 0.05 * width:
            inner = right if e_far > 0 else left
            if len(inner) >= c.min_edge_pts:
                pts = inner
        self.edge = self.fwd = None
        self.offset = c.offset
        if len(pts) >= self.cfg.min_edge_pts:
            self.edge = np.asarray(pts, float)
            # travel direction along it: its tangent at the point nearest the car, pointing away
            # from the car (the car drives along the road on a trusted frame)
            cam = self._cam(width)
            X, Z = cam.to_ground(self.edge[:, 1], self.edge[:, 0])
            ok = np.isfinite(X) & np.isfinite(Z) & (Z > 0)
            if ok.sum() >= 2:
                P = np.column_stack([X[ok], Z[ok]])
                i0 = int(np.argmin(np.hypot(P[:, 0], P[:, 1])))
                t0 = self._tangent(P, i0, k_min=2)
                if t0 is not None:
                    self.fwd = t0 if t0[1] >= 0 else -t0
                if c.keep_offset:
                    d = self._centre_dist(cam, state, P[i0])
                    if d is not None:
                        self.offset = float(np.clip(d, c.offset_min, c.offset_max))
        # turn direction: where the trusted centre goes at the far row
        if abs(e_far) > 0.05 * width:
            self._set_turn(float(np.sign(e_far)))
        else:
            self._new_turn_n = 0

    def _centre_dist(self, cam, state: LaneState, p: np.ndarray) -> float | None:
        """Ground distance (lane widths) from point p to the trusted centre line."""
        dc = self.dc
        ys = np.linspace(max(dc.far_row - 40.0, cam.horizon_y + 4.0), dc.proc_h - 1, 40)
        X, Z = cam.to_ground(np.polyval(state.center_poly, ys), ys)
        ok = np.isfinite(X) & np.isfinite(Z) & (Z > 0)
        if ok.sum() < 2:
            return None
        Q = np.column_stack([X[ok], Z[ok]])
        a, b = Q[:-1], Q[1:]
        ab = b - a
        tt = np.clip(((p - a) * ab).sum(axis=1) / np.maximum((ab * ab).sum(axis=1), 1e-12), 0.0, 1.0)
        return float(np.min(np.hypot(*(a + tt[:, None] * ab - p).T)))

    def _far_scale(self) -> float:
        dc = self.dc
        return (dc.far_row - dc.vp_y) / max(dc.near_row - dc.vp_y, 1.0)

    # ---------- tracking ----------
    def _cam(self, width: float):
        dc = self.dc
        return self.det.cam0.with_width_model(width / max(dc.near_row - dc.vp_y, 1.0), dc.vp_y)

    def _tangent(self, P: np.ndarray, i: int, k_min: int = 3) -> np.ndarray | None:
        """Unit tangent (unsigned) of the point set P at point i: principal axis of its neighbours
        within `tangent_r`, or of its k_min + 1 nearest points if fewer are that close."""
        d = np.hypot(*(P - P[i]).T)
        sel = d <= self.cfg.tangent_r
        if sel.sum() < k_min + 1:
            sel = np.argsort(d)[:k_min + 1]
        Q = P[sel] - P[sel].mean(axis=0)
        if len(Q) < 2 or not np.any(Q):
            return None
        return np.linalg.svd(Q, full_matrices=False)[2][0]

    def _component(self, a: float) -> int | None:
        """Label of the line component under last frame's edge pixels, None if not found;
        `a`: width slope (px per px below the vanishing row)."""
        c, dc = self.cfg, self.dc
        lab, stats, _cents, y0, _solid = self.det._cc
        h = lab.shape[0]
        votes: dict[int, int] = {}
        for y, x in self.edge:
            r = int(round(y)) - y0
            if r < 0 or r >= h:
                continue
            tol = max(6, int(c.match_tol * a * max(y - dc.vp_y, 1.0)))
            lo, hi = max(0, int(x) - tol), min(lab.shape[1], int(x) + tol + 1)
            if hi <= lo:
                continue
            seg = lab[max(0, r - 2):min(h, r + 3), lo:hi]
            ids = np.unique(seg[seg > 0])
            for i in ids.tolist():
                votes[i] = votes.get(i, 0) + 1
        if not votes:
            return None
        best = max(votes, key=lambda k: (votes[k], stats[k, 4]))
        return best if votes[best] >= c.min_votes else None

    def _track(self, t: float, width: float) -> LaneState | None:
        c, dc = self.cfg, self.dc
        a = width / max(dc.near_row - dc.vp_y, 1.0)
        k = self._component(a)
        if k is None:
            return None
        lab, stats, _cents, y0, _solid = self.det._cc
        bx, by, bw, bh = (int(v) for v in stats[k, :4])
        py, px = np.nonzero(lab[by:by + bh, bx:bx + bw] == k)
        ys, xs = (py + by + y0).astype(float), (px + bx).astype(float)
        cam = self._cam(width)
        keep = ys > cam.horizon_y + 2.0
        ys, xs = ys[keep], xs[keep]
        if len(ys) < c.min_votes:
            return None
        if len(ys) > c.max_pts:
            sel = np.linspace(0, len(ys) - 1, c.max_pts).round().astype(int)
            ys, xs = ys[sel], xs[sel]
        X, Z = cam.to_ground(xs, ys)
        ok = np.isfinite(X) & np.isfinite(Z) & (Z > 0)
        X, Z, ys, xs = X[ok], Z[ok], ys[ok], xs[ok]
        if len(X) < c.min_votes:
            return None
        P = np.column_stack([X, Z])
        if np.hypot(*(P.max(axis=0) - P.min(axis=0))) < c.min_len:
            return None                                    # a dash or a speck, not the edge
        d_car = np.hypot(X, Z)
        if d_car.min() > c.max_dist:
            return None
        # tangent per point from its neighbours, normal toward the car (the road side)
        D = P[:, None, :] - P[None, :, :]
        near = (D ** 2).sum(axis=2) <= c.tangent_r ** 2
        T = np.empty_like(P)
        for i in range(len(P)):
            Q = P[near[i]] - P[near[i]].mean(axis=0)
            if len(Q) < 3:
                T[i] = (np.nan, np.nan)
                continue
            _, _, vt = np.linalg.svd(Q, full_matrices=False)
            T[i] = vt[0]
        good = np.isfinite(T).all(axis=1)
        if good.sum() < c.min_votes:
            return None
        P, T, ys, xs = P[good], T[good], ys[good], xs[good]
        # travel direction: the tangent at the point nearest the car, signed to agree with last
        # frame's (the car turns a few degrees per frame, the two senses are 180 deg apart); only
        # the part of the edge ahead along it is followed (a hairpin's far side folds back)
        i0 = int(np.argmin(np.hypot(P[:, 0], P[:, 1])))
        t0 = T[i0]
        ref = self.fwd if self.fwd is not None else np.array([0.0, 1.0])
        t0 = t0 if float(t0 @ ref) >= 0 else -t0
        self.fwd = t0
        ahead = (P - P[i0]) @ t0 >= 0
        N = np.column_stack([-T[:, 1], T[:, 0]])
        N *= np.sign((N * -P).sum(axis=1))[:, None]        # toward the camera (car) at the origin
        G = P + self.offset * N
        gx, gy = cam.to_image(G[:, 0], G[:, 1])
        okg = ahead & np.isfinite(gx) & np.isfinite(gy) & (gy > cam.horizon_y + 2.0) & (G[:, 1] > 0)
        gx, gy, G = gx[okg], gy[okg], G[okg]
        self.edge = np.column_stack([ys, xs])[:: max(1, len(ys) // 60)]
        if len(gx) == 0:
            return None
        self.target = np.column_stack([gy, gx])
        poly = self._target_poly(gx, gy, G, cam, width)
        e_far = np.polyval(poly, dc.far_row) - dc.cam_x
        if abs(e_far) > 0.05 * width:
            self._set_turn(float(np.sign(e_far)))
        return self._state(t, poly, width, self.cfg.track_conf, 1)

    def _target_poly(self, gx, gy, G, cam, width: float) -> np.ndarray:
        """x(y) through the target points when they run along the image rows' normal direction
        (a function of y over >= 30 px), else a constant x at the pursuit point (the target
        point nearest the mid-row distance): the road turns across the image there."""
        dc = self.dc
        o = np.argsort(gy)
        y_s, x_s = gy[o], gx[o]
        inside = (y_s >= dc.far_row - 40) & (y_s <= dc.proc_h)
        if inside.sum() >= 3 and np.ptp(y_s[inside]) >= 30:
            yy, xx = y_s[inside], x_s[inside]
            deg = 2 if len(yy) >= 6 and np.ptp(yy) >= 60 else 1
            p = polyfit(yy, xx, deg)
            w_y = width * (yy - dc.vp_y) / max(dc.near_row - dc.vp_y, 1.0)
            if np.median(np.abs(np.polyval(p, yy) - xx) / np.maximum(w_y, 1.0)) < 0.15:
                return p
        z_look = float(cam.z_of_row(np.array([dc.mid_row]))[0])
        i = int(np.argmin(np.abs(np.hypot(G[:, 0], G[:, 1]) - z_look)))
        x = float(np.clip(gx[i], dc.cam_x - 1.5 * width, dc.cam_x + 1.5 * width))
        return np.array([x])

    # ---------- states ----------
    def _const_state(self, t: float, x: float, width: float, conf: float, tier: int) -> LaneState:
        return self._state(t, np.array([x]), width, conf, tier)

    def _state(self, t: float, poly: np.ndarray, width: float, conf: float, tier: int) -> LaneState:
        dc = self.dc
        poly = np.concatenate([np.zeros(3 - len(poly)), poly]) if len(poly) < 3 else poly
        a = width / max(dc.near_row - dc.vp_y, 1.0)
        w_at = lambda y: a * (np.asarray(y, float) - dc.vp_y)  # noqa: E731
        lat, head, kap = describe_poly(poly, dc.near_row, dc.mid_row, dc.far_row, dc.cam_x, width, w_at)
        return LaneState(t=t, center_poly=poly, left_poly=None, right_poly=None, lane_width=width,
                         lateral_err=lat, heading_err=head, curvature_ahead=kap,
                         visible=(False, False, False), fallback_tier=tier, confidence=float(conf))
