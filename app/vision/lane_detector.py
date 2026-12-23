"""Image-space road detector (stage 3a).

Target: the ROAD CENTRE, i.e. the dashed middle line. The whole road between the
two edge lines is drivable (a lane exit means crossing an edge line), so this is
the line the controller follows and the overlay draws in yellow.

Pipeline per frame (all at proc size, default 640x360):
1. Resize, then HSV only on thin bands around N scan rows (fast).
2. Per row: white runs (line paint) of plausible width, and for each run which
   side has asphalt: left edge with the road on its right ("L"), right edge with
   the road on its left ("R"), asphalt on both sides ("I", the dashed centre
   line), red beside it ("C", a curb, so an edge) or unknown ("U").
3. Three-line road model: with road centre c and one lane width w(y) =
   a*(y - y0), lines sit at c - w (left edge), c (centre) and c + w (right edge).
   Every run proposes centre candidates; each candidate is scored by how many
   runs land where the model expects lines, with matching types, minus runs
   inside a lane, minus distance to the prior beyond one lane width
   (the car normally drives in one lane, off the road centre).
4. A small dynamic programme picks one candidate per row (or skips the row).
   Transitions are second order: a path carries its slope dx/dy and the next
   row is predicted by extending it, so lines that bend hard on sharp turns
   are followed; young paths lean on convergence towards the vanishing point.
5. Lane width in px changes a lot with camera pitch, so before step 3 a vote
   over type-compatible run pairs scales w(y) for this frame; after step 4 the
   width line is re-fitted from rows where two lines were matched, and steps
   3-4 run again with it.
6. Centre points (the dashed line itself where seen, otherwise edge midpoints
   or one edge +- w; dark_on_light, S9d: a chain of dash components on the ground
   replaces them when one exists, see _dash_chain) are fitted with a degree<=2 polynomial x(y), robust by
   consensus over all minimal point subsets.
7. Ground width model (S8b) for the BEV camera's per-frame pitch: the row gaps
   of step 5 are horizontal, but where the road crosses a row at an angle psi
   (bends, heading error) the gap is the lane width / cos psi, which biased the
   pitch on bends (median horizon -10 px in the sim). The gaps are corrected by
   cos psi of the centre line on the ground and re-fitted. Matching (steps 3-5)
   keeps the horizontal model, because it matches along rows.

The detector returns the raw points as well, so the BEV stage (S7) only adds a
transform on top. It holds no state: temporal smoothing is in lane_filter.py,
which feeds its prediction back as `prior`.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import combinations
from pathlib import Path

import cv2
import numpy as np
import yaml

from app.vision.camera_model import CameraModel
from app.vision.lane_state import LaneState, describe_poly

DEFAULT_CONFIG = Path(__file__).parent / "config" / "real.yaml"

OFFSETS = np.array([-1.0, 0.0, 1.0])     # left edge, centre line, right edge, in lane widths from c
OFFSET_W = np.array([0.8, 1.0, 0.8])
TYPE_L, TYPE_R, TYPE_I, TYPE_U, TYPE_C = 0, 1, 2, 3, 4
# compatibility[run type, offset]
TYPE_COMPAT = np.array([
    #  left  centre right
    [1.0, 0.15, 0.15],   # L: asphalt on its right only
    [0.15, 0.15, 1.0],   # R: asphalt on its left only
    [0.15, 1.0, 0.15],   # I: asphalt on both sides
    [0.6, 0.7, 0.6],     # U: unknown
    [0.8, 0.05, 0.8],    # C: curb (red beside it) or a long solid line, so an edge, never the centre
])
# width vote (_vote_scale): how well a run type fits as left edge / centre / right edge, by type index
VOTE_LEFT = np.array([1.0, 0.0, 0.0, 0.3, 1.0])
VOTE_RIGHT = np.array([0.0, 1.0, 0.0, 0.3, 1.0])
VOTE_MID = np.array([0.0, 0.0, 1.0, 0.3, 0.0])
W_CENTRE, W_PAIR, W_EDGE = 1.0, 0.8, 0.4   # centre-point weights by evidence
INLIER_TOL = 0.12                          # fit inlier residual, fraction of w(y)


@dataclass(frozen=True)
class DetectorConfig:
    proc_w: int = 640
    proc_h: int = 360
    vp_x: float = 0.524 * 640
    vp_y: float = 0.498 * 360
    k_width: float = 2.47           # one lane: w(y) = k * (y - vp_y)
    white_lo: tuple = (0, 0, 147)
    white_hi: tuple = (179, 57, 255)
    white_v_rel: float = 3.0        # dark frames: V threshold = clamp(rel * median V of the scan bands,
    white_v_min: float = 110.0      #   white_v_min, white_lo V), so paint is still found
    asphalt_lo: tuple = (95, 30, 27)
    asphalt_hi: tuple = (131, 129, 90)
    red_ranges: tuple = (((0, 110, 90), (8, 255, 255)), ((170, 110, 90), (179, 255, 255)))
    curb_red_frac: float = 0.12     # red share beside a run that makes it a curb
    solid_rows: int = 6             # a chain of runs in this many consecutive scan rows is a solid line ...
    solid_near: int = 5             # ... if it starts within the nearest rows (far dashes blur together)
    solid_min_z: float = 0.45       # ... and covers this much ground (lane widths, nominal camera): near the
                                    #   car one 0.29-lane-width dash spans 7 scan rows (S8b); shorter = unsure
    dash_max_rows: int = 4          # longest segment that can still be one dash ...
    dash_max_z: float = 0.35        # ... or one that covers no more ground than this (lane widths)
    scan_top: float = 0.575         # fraction of height, far scan row
    scan_bottom: float = 0.975      # near scan row
    n_rows: int = 14
    band: int = 2                   # rows above/below each scan row
    near_row: float = 335.0         # proc px, where lateral error is measured
    mid_row: float = 290.0
    far_row: float = 245.0
    max_run_frac: float = 0.22      # widest accepted run, fraction of w(y)
    min_run_px: int = 2
    match_tol: float = 0.10         # line match tolerance, fraction of w(y) ...
    match_tol_px: float = 3.0       # ... plus this many px
    side_win: tuple = (0.05, 0.25)  # asphalt check window beside a run, fraction of w(y)
    asphalt_hi_frac: float = 0.45
    asphalt_lo_frac: float = 0.15
    side_blur: int = 1              # horizontal box blur (px) before the asphalt / red masks: sensor noise
                                    #   makes the hue of dark navy jump (S8b, sim seed 1); 0/1 = off. White is unblurred.
    inside_pen: float = 0.5         # per run lying inside a lane
    prior_gain: float = 0.6         # per lane width beyond prior_free away from the prior (capped)
    prior_free: float = 1.0         # lane widths around the prior with no cost (the car drives in a lane)
    trans_sigma: float = 0.18       # row-to-row tolerance around the slope-extended prediction, fraction of w(y)
    young_vp: float = 0.5           # weight of vanishing-point convergence in a path's prediction: young_vp ** (points - 1)
    slope_sigma: float = 0.35       # tolerance grows with |carried slope| (nearly horizontal lines bend fast)
    slope_blend: float = 0.5        # carried slope = blend * last step + (1 - blend) * previous slope
    trans_cap: float = 3.0
    skip_pen: float = 0.3
    max_skip: int = 3
    top_k: int = 8
    width_slope_range: tuple = (0.5, 1.6)   # refined width slope, fraction of k_width
    vote_min: float = 1.5           # vote density needed to trust the per-frame width scale
    width_y0_tol: float = 60.0      # refined width zero row, px from vp_y (pitch moves it)
    edge_min_zspan: float = 0.5     # single-edge centre (S8d): ground Z span (lane widths) the edge needs
    edge_max_slope: float = 1.73    #   for the normal offset; |dX/dZ| cap = tan 60 deg
    # S9c: mat polarity. light_on_dark = the dark mat with white paint (S1-S9, the sim);
    # dark_on_light = the hand-drawn race mat (white paper, black marker lines); auto = decide
    # once from the scan bands' median V over the first frames (and again after reset()).
    polarity: str = "light_on_dark"
    paper_pct: float = 75.0         # dark_on_light: paper level = this percentile of V in the scan bands
    line_v_rel: float = 0.55        #   line paint: V <= rel * paper level ...
    line_local_rel: float = 0.0     # S14y10 (0 = off): on a board of learnt hue (line_hue_learnt / guard_paper_hue) a pixel is
                                    #   line too when V <= this x the V of the paper AROUND it. Lamps ahead reflect on the
                                    #   ink: dashes at 0.67 of the paper beside them (215836), over line_v_rel x paper level
    line_local_win: int = 84        #   ... the paper around it: median of a window this wide (px)
    line_s_max: int = 255           #   ... and S <= this (near-black pixels have noisy S, so off by default)
    road_v_rel: float = 0.8         #   road surface (paper): V >= rel * paper level ...
    road_s_max: int = 60            #   ... and S <= this (brown wood / coloured floor is out)
    line_sat_delta: float = 0.0     # S14z: coloured ink (blue / red / green marker) is a line too: S >= the band's
                                    #   paper S (median S of that scan band) + this, any hue. 0 = off (black-only
                                    #   test, bit for bit). Friend's board: blue ink V 0.74-0.92 x paper (fails
                                    #   line_v_rel), S 150-250 vs paper median 16-71 (the paper itself reads bluish)
    line_sat_min: float = 0.0       #   ... and S >= this absolute floor (0 = none). Road then: S < the line threshold
    line_sat_skip_h: tuple = (8, 55)  # ... and hue NOT in [lo, hi] (OpenCV 0-179): wood / beige floor and skin are
                                    #   saturated and warm (093559 at delta 60: H 10-20, S 82-114); as ink they would
                                    #   also hide the floor from paper_guard. Blue / green / purple / red (H <= 7,
                                    #   >= 170) ink stays; orange / yellow / brown ink is not seen. (0, -1) = no skip
    line_hue_delta: float = 0.0     # S14y2 (needs line_sat_delta on): a coloured board (lecturer: race-day paper may
                                    #   be light pink, S ~35-100) raises the band's paper S, so +line_sat_delta missed
                                    #   moderate blue ink (S 100-150) there. Also ink: hue >= this (OpenCV 0-179,
                                    #   circular) from the band's own paper hue AND S >= paper S + line_hue_sat
                                    #   (skip_h still applies). Only on bands whose paper S median is >=
                                    #   line_hue_paper_s (white paper's hue is noise). 0 = off
    line_hue_sat: float = 30.0      #   ... the smaller S step for a pixel of another hue
    line_hue_paper_s: float = 20.0  #   ... band paper S median needed for its hue to count
    line_hue_paper_h: tuple = (150, 12)  # ... and the band's paper hue in [lo, hi] (wraps when lo > hi; OpenCV
                                    #   0-179): pink / magenta / salmon paper. White paper in this camera reads S
                                    #   20-86 per band, bluish (vignette, H ~100-120) or warm (lamp, H ~15-30), and
                                    #   lit unevenly across a band: without this the rule took 3-13 % of the band
                                    #   pixels as ink on the black-line boards (far rows, 233935 f900)
    auto_v_lo: float = 100.0        # auto: median band V below this -> light_on_dark, above auto_v_hi ->
    auto_v_hi: float = 125.0        #   dark_on_light; in between (hysteresis band) keep collecting
    auto_frames: int = 5            #   frames whose median of medians decides
    auto_rule: str = "median_v"     # S14y: what auto votes with. median_v = the median band V (above, absolute:
                                    #   beige floor in view at start, 095802, gave 99 and voted the dark mat);
                                    #   contrast = per scan band median V / p98 V, median over the bands. Paper fills
                                    #   most of the view, so its median sits near its brightest pixels (0.75-0.90 at
                                    #   start on every board and room, floor or lamp gradient in view); the dark
                                    #   mat's paint is thin and bright (S1 videos 0.30-0.37, old dark sim <= 0.68)
    auto_contrast: float = 0.72     #   contrast: paper when the median vote is >= this
    indirect_w: float = 0.1         # dark_on_light: fit weight factor of edge-derived centre points
                                    #   when >= 3 dash points exist (hand-drawn lanes differ in width)
    dash_chain: bool = True         # dark_on_light (S9d): a chain of >= 2 dash components (measured
                                    #   on the ground) gives the centre points instead of the path
    dash_min_px: int = 12           #   smallest dash component (px area): marker specks are noise
    dash_max_len: float = 0.8       #   longest dash on the ground, lane widths
    dash_link: float = 1.2          #   longest gap centroid to centroid on the ground, lane widths
    dash_angle: float = 35.0        #   step direction vs dash axis (deg)
    dash_aspect: float = 1.6        #   a dash needs this length/width ratio for its axis to count
    dash_gap: float = 0.3           #   end-to-end gap / mean dash length at least this: a hand-drawn
                                    #   solid line breaks into pieces with tiny gaps between them
    dash_len_w: float = 0.1         #   chain choice: score = dash_len_w * dashes - lane widths from the prior
    dash_flat: float = 10.0         #   a step this close to horizontal (deg) ends the chain: x(y)
                                    #   cannot follow it, and the mat's far side lies flat on the horizon
    dash_side_half: float = 0.0     # S14y7: > 0: a component that touches the left / right image border and is shorter
                                    #   than 2 x this on the ground (lane widths) is not a dash: dark specks at the
                                    #   border (half 0.01-0.04) made 2-dash chains out of the view (pink clip f143,
                                    #   f156, f793). The same limit on EVERY component was rejected: it cut tier 0
                                    #   by a quarter on the friend's blue board (094344). 0 = off
    dash_next: float = 0.0          # S14y7: > 0: a dash links only to its nearest continuation: a link longer than this
                                    #   x the distance to the nearest aligned dash ahead is cut. That nearest dash
                                    #   counts even when its own link is too flat for x(y) (dash_flat): the chain
                                    #   then ends there instead of jumping to the far outer line (f403). 0 = off
    chain_fit_tol: float = 0.0      # S14y7: > 0: the fitted centre must pass within this (lane widths, on the ground)
                                    #   of every chain dash point it was fitted to. On an elbow no x(y) parabola does
                                    #   and the robust fit dropped the NEAREST dash (f39: a loop, 1.2 lane widths off
                                    #   at the near row): far dashes are then left out one by one until it holds.
                                    #   0 = off
    dash_turn: bool = False         # S14y9: a dash chain that goes on with a step too flat for x(y) (dash_flat) is a hard
                                    #   turn to that side, not the chain's end: past its last steep dash the centre
                                    #   runs on at the dash_flat slope (full lock), instead of the extrapolation of
                                    #   1-2 near dashes (pink U-turns 131753 f454-458: straight on over the outer
                                    #   line). One dash with a flat continuation is a chain too (f462-463, f1206:
                                    #   before, the outer line was taken as the centre). Off = no change
    dash_elbow: float = 0.0         # S14y9 (needs dash_next): > 0 (deg): on a sharp elbow the next dash is turned more than
                                    #   dash_angle against the step to it, so the link was refused and the chain jumped to
                                    #   pieces of the outer line (131753 f1494) or was not found. The nearest dash ahead along
                                    #   this dash's own axis is now its continuation with up to this angle, and a link
                                    #   longer than dash_next x the distance to it is cut. 0 = off
    dash_tail_half: float = 0.0     # S14y10 (needs dash_turn): > 0: a flat step counts as a turn only between two dashes of at
                                    #   least this half length (lane widths). Where the outer line is worn its specks (half
                                    #   0.01-0.04) lie level in the image, and one speck with another beside it was read as
                                    #   a hard turn to that side: full LEFT lock in the right U, drive 2026-12-14 1 at 17.30 s.
                                    #   Real dashes: median 0.18, 10 % below 0.066. 0 = off
    hold_start_votes: int = 0       # S14y10 (needs dash_solid_guard): > 0: while the edge tracker holds a turn, a dash that
                                    #   dash_solid_guard refuses as a chain start (a solid line lies between it and the car)
                                    #   may start one after all, on this many of the last 3 frames: in a U the car stands
                                    #   outside its lane's near edge and that edge IS between it and the lane's own dashes
                                    #   (drive 2026-12-21, 111534 f204-f212: the hold ran on until the guard let go). Only a
                                    #   dash on the turn side of the nearest solid line, about one lane from it and parallel
                                    #   to it; sizes in STABLE lane widths (EdgeTracker.stable_width), not this frame's. 0 = off
    hold_start_dist: tuple = (0.6, 1.4)   #   ... distance from that line, lane widths
    hold_start_half: tuple = (0.10, 0.40)  #   ... half length of the dash, lane widths
    hold_start_cos: float = 0.8     #   ... |cos| between the dash and the line beside it at least this
    hold_start_z: float = 1.5       #   ... and at most this far ahead, lane widths
    far_sat: float = 0.0            # S14y9: > 0: the lane filter's gate compares the far row clipped to +- this (lane
                                    #   widths at far_row). Past ~1.6 the wheel is at full lock anyway and the far x of
                                    #   a nearly flat line is noise (1.4 / 2.4 / 4.4): no reason to drop the frame. 0 = off
    blur_min_edge: float = 0.0      # S14y7: > 0 (dark_on_light): motion blur. A frame whose sharpest brightness step
                                    #   over 4 px (share of the row's paper level, median of the 5 best of the 9
                                    #   nearest scan rows) is below this and that has no dash chain gives no
                                    #   detection: smeared dashes fade below the ink threshold and the smeared
                                    #   solid line is then taken for the centre (f793: 0.17; sharp frames 0.4-1.0)
                                    #   0 = off
    dash_solid_guard: bool = False  # S14v: a chain link whose image segment crosses a solid line component
                                    #   is cut (the car at the outer line: marks beyond it on the paper
                                    #   border / floor bent a false trusted lane outward). Off = S14t bit for bit
    dash_piece_guard: bool = False  # S14z2: a marker line that breaks into pieces in the mask (blue ink, far
                                    #   rows: 231738 f670 / f860) gave short pieces that pass as dashes, so the
                                    #   chain linked onto the edge line. A piece that continues a line component
                                    #   (solid / wider than dash_max_len, or a piece already added) in its own
                                    #   direction, across a small gap, is part of that line: not a dash, and it
                                    #   blocks links like a line (with dash_solid_guard). Off = no change
    piece_gap: float = 0.3          #   largest gap from the line's end to the piece, on the ground, lane widths
    piece_angle: float = 25.0       #   line end -> piece centroid within this angle of the line's end direction
    piece_win: int = 10             #   px around the line's end pixel that give its direction (>= 4 px needed)
    piece_ink: float = 0.0          #   > 0: only pieces with at least this share of coloured-ink pixels (S14z
                                    #   line_sat_delta mask; needs it on). Black lines on the home board break
                                    #   into pieces at far rows too, and taking those changed the home replays
                                    #   (tier 0 -1..-3 %); coloured ink is where the breaks cost exits
    piece_ahead: float = 0.0        # S14g3: > 0: a piece counts (not a dash, blocks links) only when its centroid lies
                                    #   within this many lane widths of the camera's axis on the ground. Board #2
                                    #   bend X (212528 f3240-3250, 174552 f498-508): the corner's far outer line
                                    #   crosses straight ahead (|X| < 0.2) and the chain linked onto its pieces; the
                                    #   home board's far pieces lie >= 0.5 to the side, where taking them cut real
                                    #   chains (225643 tier 0 -43). Growth along the line is unchanged. 0 = all pieces
    board_edge: bool = False        # S14g5: where the board ends. Per image column of the scan region, from the
                                    #   bottom up: paper level = median V of the nearest non-line rows; the board
                                    #   ends at the first row where V stays < board_edge_drop x that level for
                                    #   board_edge_k rows (an ink line is a dip and is skipped; the edge is a step
                                    #   that stays). Columns are independent (a flood fill leaked through the
                                    #   board's own edge line). A dash whose centroid lies above its column's edge
                                    #   row is not a dash: corridor floor tile seams past the board corner were
                                    #   linked as a chain (235216 Y3 f1561-1563 -> right flip, exit). Off = old bit for bit
    board_edge_drop: float = 0.75   #   ... a row starts the floor when the brightest of the board_edge_k rows from
    board_edge_k: int = 4           #   it up is < this x the mean of the board_edge_ref rows just below it (a
    board_edge_ref: int = 6         #   step that stays; gradual shading moves the reference along). Scaled rows
    board_edge_scale: int = 2       #   ... computed at 1 / this resolution
    board_edge_blur: int = 5        #   ... V averaged across this many (scaled) columns, ink pixels left out
    board_edge_near: int = 6        #   ... a column's paper level = mean of this many nearest (scaled) rows
    board_edge_med: int = 21        #   ... edge row smoothed by a running median over this many (scaled) columns
    board_edge_col: float = 0.6     #   ... a column whose near level is < this x the 90th percentile of the near
                                    #   rows is not paper at the bottom: no board in that column (car at the edge)
    board_edge_rel: bool = False    # S14g7: columns that are floor from the image bottom up (car at the board's
                                    #   edge on a light floor: no paper -> floor step, near level above
                                    #   board_edge_col x p90, kept as board with the floor tile seams, 113432
                                    #   f1836-1848). From the columns with a clear step in THIS frame (raw step that
                                    #   the median keeps, >= board_edge_med columns): paper level = median V just
                                    #   below their step, floor level = median V just above it. A column with no
                                    #   step of its own whose bottom level is nearer the floor level than the paper
                                    #   level (below their midpoint) has no board. No step anywhere: nothing, as before
    # S13d-b clutter guard (dark_on_light only; off = the S13d detector bit for bit): a detection
    # is dropped (the filter holds) when its road centre does not lie on the paper. Facing the
    # floor beyond the board edge, the centre implied from the board's edge line, or a chain of
    # dark marks on the floor, lands on the floor: about as bright as the paper (V 140-200 vs
    # 180-240), so the global road test took it for road, but locally darker and warm-tinted.
    # Floor colour: wood / beige / skin is caught by the warm test and a darker floor by brightness;
    # a bright neutral (grey / white) floor passes as paper, so the guard then does nothing (no extra
    # holds). If the paper itself reads warm at start-up, or the start-up view is mostly warm floor,
    # the warm test switches off and only brightness is left: it can only drop fewer detections.
    paper_guard: bool = False
    guard_pct: float = 90.0         #   local paper level = this percentile of V on each scan band
    guard_v_rel: float = 0.7        #   paper = V >= rel * local level ...
    guard_level_floor: float = 0.8  #   local level >= this x the brightest band's level (0 = off): a band
                                    #   with no paper in it otherwise takes the floor as its paper level
    guard_warm: tuple = (5, 55, 6)  #   ... and not warm: hue in [lo, hi] (OpenCV 0-179) with S >= the
                                    #   third value is floor / wood / skin (S13b board: paper neutral,
                                    #   S ~5, or bluish at the vignetted sides; floor H 22-50, S 4-30)
    guard_ref_frames: int = 5       #   warm test dropped (brightness only) when the paper itself reads
    guard_warm_paper: float = 0.2   #   warm: the share of warm pixels among the band pixels at or above the
                                    #   local level, median over the first frames after reset() (the car
                                    #   starts on the board), is at least this (S9c mat: far rows H 15-24)
    guard_centre_win: float = 0.15  #   +- this * w(y) around the centre on each scan row it crosses ...
    guard_centre_frac: float = 0.5  #   ... must be at least this paper share (line pixels left out)
    guard_warm_dark: bool = False   # S14y: a centre that fails only through warm pixels is dropped only if the
                                    #   brightness test alone fails on >= 1 judged row too (card option c): warm
                                    #   lamp light tints the paper, the floor beyond the board is also darker there
    guard_dark_rows: float = 1.0    #   ... on a row among the nearest this share of the scan rows (1 = any row)
    guard_rows: float = 1.0         # S14y: only the nearest this share of the scan rows is judged (1 = all). The
                                    #   farthest rows look past the board's far edge whenever the car heads at it
                                    #   (warm room 093559: floor + warm-lit paper there dropped 45 % of frames);
                                    #   facing the floor off the board (204940) the near rows are floor as well
    guard_sides: bool = False       #   each half window on its own (S13d-b A/B: with win 0.6, 3 instead of 5
                                    #   false locks on 204940, but road holds 9.7 -> 12.5 %; kept off)
    guard_need_view: str = "off"    # S14y2: a detection whose centre is outside the image on every scan row
                                    #   (nothing to judge) is dropped instead of passed: "always", or "stop" =
                                    #   only while the pipeline's edge tracker is stopped (`track_stopped`, set
                                    #   per frame). 094344 f287: lanes on a curtain, centre out of view, re-locked
                                    #   a stopped car; "always" also cut short bend holds (225805 stop 62 -> 110)
    guard_board_edge: bool = False  # S14g8: with board_edge, a centre whose nearest in-view scan rows lie past the
                                    #   board's edge (the row above its column's edge row on more than half of the
                                    #   nearest half of the rows the guard judges) fails: the board's own outer line
                                    #   taken as the far-side edge puts the centre one lane width out on a grey floor
                                    #   that passes the brightness test (113432 f1042-1046 / f1843-1848, 235216 f1562-1565)
    guard_lat_win: float = 0.0      # S14y2: > 0 = guard_warm_dark's brightness rows may also pass against a LATERAL
                                    #   paper level: per column block (guard_lat_blocks across the image) the
                                    #   guard_pct level of the band, then the guard_lat_q quantile over the blocks
                                    #   within +- this x w(y) of each column. Window light from one side leaves the
                                    #   far paper on the other side < 0.7 x the band's level (093559 f1500). 0 = off.
    guard_lat_floor: float = 0.5    #   ... the local level never below this x the band level (a band or window
                                    #   full of floor still fails) and never above the band level
    guard_lat_blocks: int = 32      #   ... column blocks per band (640 px proc: 20 px each)
    guard_lat_step: float = 0.8     #   ... > 0: no rescue past the first row darker than this x the row before
    guard_lat_far: float = 0.75     #   ... > 0: a step at a row >= this x n_rows is the board's far edge: the
                                    #   rows past it are not judged (093559 f322: the centre runs past the edge)
    guard_lat_q: float = 0.5        #   ... quantile over the window's blocks (1 = max; lower ignores a glare spot)
    guard_lat_anchor: int = 2       #   ... used only on guard_warm_dark's brightness rows, and only when the
                                    #   nearest this many scan rows are judged (centre in view) and pass the
                                    #   full paper test: band level and not warm (0 = no anchor)
    # S14y4: learnt board hue on a COLOURED board (pink corrugated plastic, S14y3). Learnt by paper_guard over its
    # guard_ref_frames start-up frames (the car starts on the board): median S of the bright non-line band pixels
    # >= board_hue_min_s -> their circular mean hue; a white board learns nothing and both rules stay off.
    board_hue_min_s: float = 30.0   #   paper S median needed to learn a board hue
    board_hue_h: tuple = (140, 16)  #   ... and the hue in [lo, hi] (wraps): pink / magenta / salmon only; warm-lit
                                    #   white paper (H 15-30, S14y2) or a bluish vignette learns nothing
    guard_paper_hue: float = 0.0    # S14y4 (1): > 0 = a guard pixel is paper only if its hue is within +- this of the
                                    #   learnt board hue (pixels at or above the band's guard_pct level are exempt:
                                    #   glare whitens the board and its hue is noise). Also the brightness path of
                                    #   guard_warm_dark / guard_lat_win: the grey tile past a pink board (H 16-20,
                                    #   0.71-0.85 x the board) passed by brightness (S14y3 Q4). 0 = off
    guard_hue_rows: float = 1.0     #   ... only on the nearest this share of the scan rows (a lamp ahead tints the
                                    #   far rows warmer; facing off the board the near rows are floor too)
    line_hue_learnt: float = 0.0    # S14y4 (2): > 0 = the hue rule's paper-hue gate (line_hue_paper_h) becomes learnt
                                    #   board hue +- this once a hue is learnt (fixed range before / on white boards):
                                    #   a board read at H 13-15 (salmon / warm AWB) lost blue ink (S14y3 Q1). 0 = off

    chain_pink: float = 0.0         # S14y14: > 0: on a board of learnt hue (paper_guard) a dash of the chain counts as on the board
                                    #   when at least this share of the pixels around it has the board's colour (`_board_shares`).
                                    #   A chain with a dash off the board and fewer than 2 on it gives no detection this frame:
                                    #   floor seams (0.0) and the foot of a bottle (0.4-0.6) past the pink board's edge turned the
                                    #   hold side (135411 f354 / f356, 171110 f175-177). Not the edge lines then: they take the same
                                    #   specks for the centre (135411 f351-357: +1.9 to +5.8 lane widths at tier 0). Any other
                                    #   chain stays whole: shortening it cost stops in the sim. 0 = off

    @classmethod
    def from_yaml(cls, path: Path | str = DEFAULT_CONFIG) -> "DetectorConfig":
        cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        w, h = cfg["proc"]["width"], cfg["proc"]["height"]
        col = cfg["colors_hsv"]
        kw = dict(
            proc_w=w, proc_h=h,
            vp_x=cfg["vanishing_point"]["x_frac"] * w,
            vp_y=cfg["vanishing_point"]["y_frac"] * h,
            k_width=cfg["lane_width"]["k"],
            white_lo=tuple(col["white"]["lo"]), white_hi=tuple(col["white"]["hi"]),
            asphalt_lo=tuple(col["asphalt"]["lo"]), asphalt_hi=tuple(col["asphalt"]["hi"]),
            red_ranges=tuple((tuple(r["lo"]), tuple(r["hi"])) for r in col["red"]["ranges"]),
        )
        for key, val in (cfg.get("detector") or {}).items():
            kw[key] = tuple(val) if isinstance(val, list) else val
        return cls(**kw)

    @staticmethod
    def overrides(path: Path | str | None) -> dict:
        """S14v: the `detector:` section of a tuned controller file (e.g. `dash_solid_guard: true`),
        applied on top of real.yaml with dataclasses.replace; {} when absent (= the old behaviour)."""
        if not path:
            return {}
        sec = (yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}).get("detector") or {}
        return {k: tuple(v) if isinstance(v, list) else v for k, v in sec.items()}

    def width_at(self, y):
        return self.k_width * (np.asarray(y, float) - self.vp_y)

    @property
    def cam_x(self) -> float:
        return self.proc_w / 2.0


@dataclass
class Detection:
    """Raw detector output for one frame; `state` is None when nothing usable was found."""
    rows: np.ndarray                                       # scan rows (proc px), near to far
    runs: list[np.ndarray]                                 # per row: (n, 3) x, width, type
    center_pts: np.ndarray = field(default_factory=lambda: np.empty((0, 3)))  # y, x, weight
    line_pts: tuple = (np.empty((0, 2)),) * 3              # y, x per line: left edge, centre, right edge
    width_model: tuple[float, float] = (0.0, 0.0)          # w(y) = a * (y - y0), refined on this frame
    ground_width_model: tuple[float, float] | None = None  # same, gaps corrected to the ground normal (BEV pitch)
    state: LaneState | None = None
    ms: float = 0.0
    guard_dropped: bool = False                            # S14b: paper_guard dropped this frame's state
    chain_drop: bool = False                               # S14y14 chain_pink: dash chain off the board, no state


@lru_cache(maxsize=64)
def _subsets(n: int, k: int) -> np.ndarray:
    return np.array(list(combinations(range(n), k)))


@lru_cache(maxsize=64)
def _pairs(n: int) -> tuple[np.ndarray, np.ndarray]:
    """Index pairs a < b in loop order (a outer, b inner)."""
    return np.triu_indices(n, 1)


def _median_u8(img: np.ndarray, ch: int) -> float:
    """np.median(img[..., ch]) of a uint8 image from its histogram (same value, ~10x faster)."""
    cs = np.cumsum(cv2.calcHist([img], [ch], None, [256], [0, 256]).ravel().astype(np.int64))
    n = int(cs[-1])
    hi = int(np.searchsorted(cs, n // 2, side="right"))
    if n % 2:
        return float(hi)
    lo = int(np.searchsorted(cs, n // 2 - 1, side="right"))
    return (lo + hi) / 2.0


def _percentile_u8(img: np.ndarray, ch: int, q: float) -> float:
    """Lower q-th percentile of a uint8 channel from its histogram."""
    cs = np.cumsum(cv2.calcHist([img], [ch], None, [256], [0, 256]).ravel().astype(np.int64))
    return float(np.searchsorted(cs, q / 100.0 * cs[-1], side="left"))


def polyfit(x: np.ndarray, y: np.ndarray, deg: int, w: np.ndarray | None = None) -> np.ndarray:
    """np.polyfit (same steps, so the same result) without its argument checks and wrapper
    overhead; the detector calls it ~10 times a frame (S8c). No RankWarning."""
    lhs = np.vander(np.asarray(x, float), deg + 1)
    rhs = np.asarray(y, float) + 0.0
    if w is not None:
        w = np.asarray(w, float)
        lhs *= w[:, None]
        rhs *= w
    scale = np.sqrt((lhs * lhs).sum(axis=0))
    lhs /= scale
    c = np.linalg.lstsq(lhs, rhs, len(x) * np.finfo(float).eps)[0]
    return c / scale


def fit_degree(y: np.ndarray) -> int:
    """Polynomial degree the centre points support, from their image rows (proc px);
    -1 = too little, fall back to a straight line through the vanishing point."""
    span = np.ptp(y) if len(y) else 0.0
    if len(y) >= 5 and span >= 60:
        return 2
    if len(y) >= 2 and span >= 15:
        return 1
    return -1


def robust_polyfit(u: np.ndarray, v: np.ndarray, wt: np.ndarray, deg: int, scale: np.ndarray) -> np.ndarray:
    """Weighted polyfit v(u) of degree `deg`, robust by consensus over every minimal subset
    (deg + 1 points; at most C(14, 3) = 364), so a couple of junk points at one end (e.g. a
    checkered start line that looks like dashes) cannot bend the fit; then least squares on
    the inliers. A residual counts as an inlier below INLIER_TOL * scale (one lane width at
    that point). Shared by the image fit and the BEV fit (camera_model.py)."""
    sub = _subsets(len(u), deg + 1)
    V = np.vander(u, deg + 1)
    try:
        polys = np.linalg.solve(V[sub], v[sub][..., None])[..., 0]   # (S, deg + 1)
    except np.linalg.LinAlgError:
        polys = np.array([polyfit(u, v, deg)])
    res = np.abs(polys @ V.T - v[None, :]) / scale[None, :]      # (S, n)
    inl = res < INLIER_TOL
    score = (inl * wt[None, :]).sum(axis=1) - 0.01 * np.where(inl, res, INLIER_TOL).sum(axis=1)
    keep = inl[int(score.argmax())]
    if keep.sum() < deg + 2:
        keep = np.ones(len(u), bool)
    p = polyfit(u[keep], v[keep], deg, w=np.sqrt(wt[keep]))
    new = np.abs(np.polyval(p, u) - v) / scale < INLIER_TOL
    if new.sum() >= deg + 2 and not (new == keep).all():
        p = polyfit(u[new], v[new], deg, w=np.sqrt(wt[new]))
    return p


def _fit(pts: np.ndarray, w_at, vp: tuple[float, float]) -> np.ndarray:
    """Weighted robust polyfit x(y) of degree <= 2; pts is (n, 3) y, x, weight."""
    y, x, wt = pts[:, 0], pts[:, 1], pts[:, 2]
    deg = fit_degree(y)
    if deg < 0:
        # too little: a straight line through the points towards the vanishing point
        vx, vy = vp
        xm = np.average(x, weights=wt)
        slope = (xm - vx) / (y.mean() - vy)
        return np.array([slope, xm - slope * y.mean()])
    return robust_polyfit(y, x, wt, deg, w_at(y))


class LaneDetector:
    def __init__(self, cfg: DetectorConfig | None = None):
        self.cfg = cfg or DetectorConfig.from_yaml()
        c = self.cfg
        self.rows = np.linspace(c.scan_bottom * c.proc_h, c.scan_top * c.proc_h, c.n_rows).round().astype(int)
        self.widths = c.width_at(self.rows)
        self.cam0 = CameraModel.from_detector(c)
        self.z_rows = self.cam0.z_of_row(self.rows.astype(float))   # ground, lane widths
        b = c.band
        self.band_idx = (self.rows[:, None] + np.arange(-b, b + 1)[None, :]).clip(0, c.proc_h - 1)
        self.white_lo, self.white_hi = np.array(c.white_lo, np.uint8), np.array(c.white_hi, np.uint8)
        self.asph_lo, self.asph_hi = np.array(c.asphalt_lo, np.uint8), np.array(c.asphalt_hi, np.uint8)
        self.red = [(np.array(lo, np.uint8), np.array(hi, np.uint8)) for lo, hi in c.red_ranges]
        if c.polarity not in ("light_on_dark", "dark_on_light", "auto"):
            raise ValueError(f"polarity must be light_on_dark, dark_on_light or auto, not {c.polarity!r}")
        if c.auto_rule not in ("median_v", "contrast"):
            raise ValueError(f"auto_rule must be median_v or contrast, not {c.auto_rule!r}")
        self._cc_kernel = np.ones((3, 1), np.uint8)
        self._edge_kernel = np.ones((5, 3), np.uint8)       # S14g5 board_edge: ink + its fringe
        self._last_polarity: str | None = None      # set per frame by _paint_masks
        self._sat_thr: np.ndarray | None = None      # S14z per-band ink S threshold (_paint_masks)
        self._hue_bands: list | None = None          # S14y2 per-band paper hue rule (_paint_masks)
        self._roi_hsv: np.ndarray | None = None      # scan region in HSV, paper frames only (_scan)
        self._local_ink: np.ndarray | None = None    # S14y10 line_local_rel: extra line pixels of the scan region
        self._board_top: np.ndarray | None = None    # S14g5 board_edge: per column, row where the board ends
        self.edge_dropped = 0                        # S14g5: dash components dropped past the edge, this frame
        self.chain_drop = False                      # S14y14 chain_pink dropped this frame's chain
        self._lat_cum: np.ndarray | None = None      # S14y2 guard_lat_win brightness cumsums (_paper_bands)
        self._vsum_cum: np.ndarray | None = None     # S14y2 guard_lat_step: cumsum of non-line V per band
        self.track_stopped = False                   # S14y2 guard_need_view "stop": set by the pipeline per frame
        self.hold_turn = 0.0                         # S14y10 hold_start_votes, set by the pipeline per frame: the side
        self.stable_width: float | None = None       #   of a running hold (0 = no hold), the stable lane width at near_row
        if c.guard_need_view not in ("off", "stop", "always"):
            raise ValueError(f"guard_need_view must be off, stop or always, not {c.guard_need_view!r}")
        self.guard_drops = 0                         # S14b: detections dropped by paper_guard (never reset)
        self.reset()

    def reset(self) -> None:
        """Forget the auto polarity decision (a new run, or the car was put back on the mat)."""
        self.polarity = None if self.cfg.polarity == "auto" else self.cfg.polarity
        self._auto_v: list[float] = []
        self._paper_refs: list[float] = []      # S13d-b warm share of the paper, learnt after reset
        self._paper_ref: float | None = None
        self._hue_refs: list[tuple[float, float, float]] = []   # S14y4 (sin, cos, S median) per start-up frame
        self.board_hue: float | None = None     # S14y4 learnt board hue (OpenCV 0-179), None = white / not learnt
        self._hold_hits: deque = deque(maxlen=3)    # S14y10: per frame, the hold side a refused dash fitted (0 = none)

    def _band_contrast(self, hsv: np.ndarray) -> float:
        """S14y auto_rule contrast: median over the scan bands of (band median V / band p98 V).
        Relative per band, so no room brightness, tint or top-to-bottom gradient enters it."""
        V = hsv[..., 2].reshape(len(self.rows), -1)
        n = V.shape[1] - 1
        k50, k98 = n // 2, int(round(0.98 * n))
        part = np.partition(V, (k50, k98), axis=1)
        return float(np.median(part[:, k50] / np.maximum(part[:, k98], 1).astype(float)))

    def _polarity_for(self, med_v: float, hsv: np.ndarray | None = None) -> str:
        """auto: the first `auto_frames` frames vote with their median band V; a frame inside
        the hysteresis band does not vote. Decided once, never per frame (feet or floor in view
        would flip it). Until then each frame uses its own guess, paper only above auto_v_hi.
        auto_rule contrast (S14y): every frame votes with its band contrast instead."""
        c = self.cfg
        if self.polarity is not None:
            return self.polarity
        if c.auto_rule == "contrast" and hsv is not None:
            r = self._band_contrast(hsv)
            self._auto_v.append(r)
            if len(self._auto_v) >= c.auto_frames:
                self.polarity = "dark_on_light" if np.median(self._auto_v) >= c.auto_contrast else "light_on_dark"
                return self.polarity
            return "dark_on_light" if r >= c.auto_contrast else "light_on_dark"
        if med_v <= c.auto_v_lo or med_v >= c.auto_v_hi:
            self._auto_v.append(med_v)
        # provisional, until decided: paper only when clearly bright (a bright sim frame, beige
        # floor in view, reaches 114; the paper clips 143-233 after the first frames)
        guess = "dark_on_light" if med_v >= c.auto_v_hi else "light_on_dark"
        if len(self._auto_v) >= c.auto_frames:
            self.polarity = "dark_on_light" if np.median(self._auto_v) >= c.auto_v_hi else "light_on_dark"
            return self.polarity
        return guess

    def _paint_masks(self, hsv: np.ndarray, hsv_s: np.ndarray):
        """(line paint, road surface) masks of the scan bands. light_on_dark: white paint and the
        hue-based asphalt range (S1). dark_on_light: both relative to the paper level, so a
        dimmer or brighter room needs no new constants; inverted brown wood no longer looks like
        road (it fell inside the asphalt hue range)."""
        c = self.cfg
        med_v = _median_u8(hsv, 2)
        self._last_polarity = self._polarity_for(med_v, hsv)
        self._sat_thr = None
        if self._last_polarity == "light_on_dark":
            v_thr = float(np.clip(c.white_v_rel * med_v, c.white_v_min, self.white_lo[2]))
            lo = self.white_lo.copy()
            lo[2] = int(v_thr)
            return cv2.inRange(hsv, lo, self.white_hi), cv2.inRange(hsv_s, self.asph_lo, self.asph_hi)
        paper = _percentile_u8(hsv, 2, c.paper_pct)
        self._line_hi = np.array([179, c.line_s_max, int(c.line_v_rel * paper)], np.uint8)
        line = cv2.inRange(hsv, np.zeros(3, np.uint8), self._line_hi)
        road = cv2.inRange(hsv_s, np.array([0, 0, min(255, int(np.ceil(c.road_v_rel * paper)))], np.uint8),
                           np.array([179, c.road_s_max, 255], np.uint8))
        if c.line_sat_delta > 0:
            # S14z: per band paper S (median: paper fills most of a band), so bluish paper at the
            # vignetted sides or under cold light raises its own threshold; road = bright and below it
            n = len(self.rows)
            S = cv2.extractChannel(hsv, 1)
            Ss = S.reshape(n, -1)[:, ::4]            # every 4th pixel: the paper median, 4x cheaper
            k = (Ss.shape[1] - 1) // 2
            med = np.partition(Ss, k, axis=1)[:, k].astype(float)
            self._sat_thr = np.clip(np.ceil(np.maximum(med + c.line_sat_delta, c.line_sat_min)), 1, 255).astype(int)
            nb = hsv.shape[0] // n
            slabs = [(b * nb, (b + 1) * nb, int(t)) for b, t in enumerate(self._sat_thr)]
            over = self._s_over(S, slabs)
            self._hue_bands = self._paper_hue(hsv, n, med) if c.line_hue_delta > 0 else None
            hslabs = [(b * nb, (b + 1) * nb, b) for b in range(n)]
            if self._hue_bands is not None:
                over |= self._hue_over(hsv, hslabs)
            line = line | self._sat_ink(hsv, over)
            over_s = over if hsv_s is hsv else self._s_over(cv2.extractChannel(hsv_s, 1), slabs)
            if hsv_s is not hsv and self._hue_bands is not None:
                over_s |= self._hue_over(hsv_s, hslabs)
            vmin = min(255, int(np.ceil(c.road_v_rel * paper)))
            bright = cv2.threshold(cv2.extractChannel(hsv_s, 2), vmin - 1, 255, cv2.THRESH_BINARY)[1]
            road = cv2.bitwise_and(bright, cv2.bitwise_not(over_s))   # road = bright and below the ink threshold
        return line, road

    def _line_mask_roi(self, roi: np.ndarray, y0: int) -> np.ndarray:
        """Line mask of the whole scan region (rows y0..), same test as _paint_masks: dark, or with
        line_sat_delta (S14z) saturated above the paper S of the nearest scan band."""
        line = cv2.inRange(roi, np.zeros(3, np.uint8), self._line_hi)
        if self._sat_thr is not None:
            r = self.rows - y0                              # near to far (descending)
            cut = np.concatenate([[roi.shape[0]], (r[:-1] + r[1:] + 1) // 2, [0]]).clip(0, roi.shape[0])
            slabs = [(int(cut[b + 1]), int(cut[b]), int(t)) for b, t in enumerate(self._sat_thr) if cut[b] > cut[b + 1]]
            over = self._s_over(cv2.extractChannel(roi, 1), slabs)
            if self._hue_bands is not None:
                over |= self._hue_over(roi, [(int(cut[b + 1]), int(cut[b]), b) for b in range(len(self._sat_thr))
                                             if cut[b] > cut[b + 1]])
            ink = self._sat_ink(roi, over)
            self._ink_roi = ink                             # S14z2 piece_ink
            line |= ink
        else:
            self._ink_roi = None
        if self._local_ink is not None:
            line |= self._local_ink
        return line

    def _local_line(self, roi: np.ndarray) -> np.ndarray | None:
        """S14y10 line_local_rel: 0 / 255 mask of the scan region (HSV), pixels darker than line_local_rel x the
        paper around them. Only on a coloured board (learnt hue) and only where most of the window has that hue:
        a white board, floor, feet and furniture stay with the global test. Paper level = median V of the window
        at 1/4 scale (a line fills far less than half of it)."""
        c = self.cfg
        if c.line_local_rel <= 0 or self.board_hue is None:
            return None
        h, w = roi.shape[:2]
        small = cv2.resize(roi, (w // 4, max(h // 4, 1)), interpolation=cv2.INTER_NEAREST)
        k = max(3, c.line_local_win // 4) | 1
        d = np.abs(np.arange(256) - self.board_hue)
        lut = np.where(np.minimum(d, 180.0 - d) <= (c.guard_paper_hue or c.line_hue_learnt), 255, 0).astype(np.uint8)
        board = cv2.bitwise_and(cv2.LUT(cv2.extractChannel(small, 0), lut),
                                cv2.threshold(cv2.extractChannel(small, 1), c.board_hue_min_s - 1, 255, cv2.THRESH_BINARY)[1])
        if not board.any():
            return None
        board = cv2.resize(cv2.medianBlur(board, k), (w, h), interpolation=cv2.INTER_NEAREST)
        level = cv2.resize(cv2.medianBlur(cv2.extractChannel(small, 2), k), (w, h), interpolation=cv2.INTER_LINEAR)
        dark = cv2.compare(cv2.extractChannel(roi, 2), cv2.convertScaleAbs(level, alpha=c.line_local_rel), cv2.CMP_LE)
        return cv2.bitwise_and(dark, board)

    @staticmethod
    def _s_over(S: np.ndarray, slabs) -> np.ndarray:
        """0 / 255 mask of S >= thr per slab of rows (r0, r1, thr); single-channel threshold per slab."""
        out = np.zeros_like(S)
        for r0, r1, t in slabs:
            out[r0:r1] = cv2.threshold(S[r0:r1], t - 1, 255, cv2.THRESH_BINARY)[1]
        return out

    def _paper_hue(self, hsv: np.ndarray, n: int, med: np.ndarray) -> list:
        """S14y2 line_hue_delta: per scan band, None (paper about neutral: its hue is noise) or
        (S threshold, 256-entry hue LUT: 255 where the hue is >= line_hue_delta from the paper's).
        Paper hue = circular mean hue of the band's pixels within +-15 S of its median S."""
        c = self.cfg
        H = cv2.extractChannel(hsv, 0).reshape(n, -1)[:, ::4].astype(float)
        S = cv2.extractChannel(hsv, 1).reshape(n, -1)[:, ::4].astype(float)
        idx = np.arange(256, dtype=float)
        out = []
        for b in range(n):
            sel = np.abs(S[b] - med[b]) <= 15
            if med[b] < c.line_hue_paper_s or not sel.any():
                out.append(None)
                continue
            a = H[b][sel] * (np.pi / 90.0)
            h0 = (np.degrees(np.arctan2(np.sin(a).mean(), np.cos(a).mean())) / 2.0) % 180.0
            if c.line_hue_learnt > 0 and self.board_hue is not None:    # S14y4: gate on the learnt board hue
                dh = abs(h0 - self.board_hue)
                gate = min(dh, 180.0 - dh) <= c.line_hue_learnt
            else:
                lo, hi = c.line_hue_paper_h
                gate = (lo <= h0 <= hi) if lo <= hi else (h0 >= lo or h0 <= hi)
            if not gate:
                out.append(None)
                continue
            d = np.abs(idx - h0)
            d = np.minimum(d, 180.0 - d)
            lut = np.where((d >= c.line_hue_delta) & (idx < 180), 255, 0).astype(np.uint8)
            out.append((int(min(255, np.ceil(med[b] + c.line_hue_sat))), lut))
        return out

    def _hue_over(self, hsv: np.ndarray, slabs) -> np.ndarray:
        """0 / 255 mask: per slab of rows (r0, r1, band), S >= the band's hue-rule threshold and hue
        far from its paper hue (_paper_hue); bands without a paper hue give 0."""
        S, H = cv2.extractChannel(hsv, 1), cv2.extractChannel(hsv, 0)
        out = np.zeros_like(S)
        for r0, r1, b in slabs:
            hb = self._hue_bands[b]
            if hb is None:
                continue
            t, lut = hb
            s_ok = cv2.threshold(S[r0:r1], t - 1, 255, cv2.THRESH_BINARY)[1]
            out[r0:r1] = cv2.bitwise_and(s_ok, cv2.LUT(H[r0:r1], lut))
        return out

    def _sat_ink(self, hsv: np.ndarray, over: np.ndarray) -> np.ndarray:
        """S14z coloured ink (0 / 255): saturated (`over`, from _s_over) and hue outside line_sat_skip_h."""
        lo, hi = self.cfg.line_sat_skip_h
        if hi < lo:
            return over
        warm = cv2.inRange(cv2.extractChannel(hsv, 0), lo, hi)
        return cv2.bitwise_and(over, cv2.bitwise_not(warm))

    # ---------- steps 1+2: runs ----------
    def _scan(self, proc: np.ndarray) -> list[np.ndarray]:
        c = self.cfg
        nb = self.band_idx.shape[1]
        self._roi_hsv = None
        self._local_ink = None
        self._board_top = None
        self.edge_dropped = 0
        if self.polarity == "dark_on_light" and c.side_blur <= 1:
            # paper mat (decided): _mark_solid_cc needs the whole scan region in HSV anyway, so
            # convert it once and take the bands from it (cvtColor is per pixel: same values)
            y0 = int(self.band_idx.min())
            self._roi_hsv = cv2.cvtColor(proc[y0:int(self.band_idx.max()) + 1], cv2.COLOR_BGR2HSV)
            hsv = hsv_s = self._roi_hsv[self.band_idx.ravel() - y0]
        else:
            bands = proc[self.band_idx.ravel()]
            hsv = cv2.cvtColor(bands, cv2.COLOR_BGR2HSV)
            if c.side_blur > 1:      # horizontal only: the stacked rows belong to different scan bands
                hsv_s = cv2.cvtColor(cv2.blur(bands, (c.side_blur, 1)), cv2.COLOR_BGR2HSV)
            else:
                hsv_s = hsv
        white, asph = self._paint_masks(hsv, hsv_s)
        if self._roi_hsv is not None:
            self._local_ink = self._local_line(self._roi_hsv)
            if self._local_ink is not None:
                white |= self._local_ink[self.band_idx.ravel() - y0]
        self._guard_cum = None
        self._edge_step = self._sharpness(hsv) if c.blur_min_edge > 0 and self._last_polarity == "dark_on_light" else None
        # only on a mat DECIDED to be paper (fixed in the config, or auto after its vote), never
        # on the provisional per-frame guess: a bright start-up frame on the dark mat must neither
        # run the guard nor feed its paper reference
        if c.paper_guard and self.polarity == "dark_on_light" and self._last_polarity == "dark_on_light":
            self._paper_bands(hsv, white)
        white = white.reshape(c.n_rows, nb, -1)
        asph = asph.reshape(c.n_rows, nb, -1)
        red = np.zeros(hsv.shape[:2], np.uint8)
        for lo, hi in self.red:
            red |= cv2.inRange(hsv_s, lo, hi)
        red = red.reshape(c.n_rows, nb, -1)
        wcount = np.count_nonzero(white, axis=1)
        n, W = c.n_rows, c.proc_w
        zero = np.zeros((n, 1))
        acum = np.concatenate([zero, np.cumsum(np.count_nonzero(asph, axis=1), axis=1)], axis=1).ravel()
        rcum = np.concatenate([zero, np.cumsum(np.count_nonzero(red, axis=1), axis=1)], axis=1).ravel()
        need = max(2, nb // 2)
        # all rows at once (S8c): run starts/ends as (row, col) pairs in row-major order
        on = np.zeros((n, W + 2), np.int8)
        on[:, 1:-1] = wcount >= need
        d = np.diff(on, axis=1)
        row, s = np.nonzero(d == 1)
        e = np.nonzero(d == -1)[1]
        w = self.widths[row]
        width = e - s
        ok = (width >= c.min_run_px) & (width <= np.maximum(c.max_run_frac * w, 4))
        row, s, e, width, w = row[ok], s[ok], e[ok], width[ok], w[ok]
        a0, a1 = c.side_win[0] * w, c.side_win[1] * w
        base = row * (W + 1)                   # flat index of each run's row in the cumsums

        def frac(lo, hi, cum):
            lo, hi = np.clip(lo, 0, W).astype(int), np.clip(hi, 0, W).astype(int)
            f = (cum[base + hi] - cum[base + lo]) / (nb * np.maximum(hi - lo, 1))
            return np.where(hi - lo >= 3, f, np.nan)

        aL, aR = frac(s - a1, s - a0, acum), frac(e + a0, e + a1, acum)
        rL, rR = frac(s - a1, s, rcum), frac(e, e + a1, rcum)
        t = np.full(len(s), TYPE_U)
        hi, lo = c.asphalt_hi_frac, c.asphalt_lo_frac
        with np.errstate(invalid="ignore"):
            t[(aL >= hi) & (aR >= hi)] = TYPE_I
            t[(aR >= hi) & (aL <= lo)] = TYPE_L
            t[(aL >= hi) & (aR <= lo)] = TYPE_R
            t[(np.fmax(rL, rR) >= c.curb_red_frac) & (t != TYPE_L) & (t != TYPE_R)] = TYPE_C
        allruns = np.column_stack([(s + e - 1) / 2.0, width, t]).astype(float)
        out = np.split(allruns, np.searchsorted(row, np.arange(1, n)))
        if self._last_polarity == "dark_on_light":
            self._mark_solid_cc(proc, out, row, s, e)
        else:
            self._mark_solid(out)
        return out

    def _sharpness(self, hsv: np.ndarray) -> float:
        """S14y7: largest V step over 4 px per scan row / that row's paper level (p90), median of the 5 largest
        among the 9 nearest rows. A marker line's edge gives 0.4-1 of the paper level, smeared by motion < 0.25."""
        V = hsv[..., 2].reshape(len(self.rows), -1, self.cfg.proc_w)[:9, self.band_idx.shape[1] // 2].astype(np.int16)
        k = int(0.9 * (V.shape[1] - 1))
        lev = np.maximum(np.partition(V, k, axis=1)[:, k], 30)
        step = np.abs(V[:, 4:] - V[:, :-4]).max(axis=1) / lev
        return float(np.median(np.sort(step)[-5:]))

    def _paper_bands(self, hsv: np.ndarray, line: np.ndarray) -> None:
        """S13d-b: paper mask of the scan bands, judged against each band's LOCAL paper level
        (not the global one, so a shadow across part of the board does not fail it), minus warm
        pixels unless the paper itself reads warm. Leaves per-band cumulative column counts of
        paper and line pixels for _centre_on_paper."""
        c = self.cfg
        n, W = len(self.rows), c.proc_w
        bands = hsv.reshape(n, -1, W, 3)
        V = bands[..., 2].reshape(n, -1)
        k = int(round(c.guard_pct / 100.0 * (V.shape[1] - 1)))
        lev = np.partition(V, k, axis=1)[:, k]
        if c.guard_level_floor > 0:
            lev = np.maximum(lev, c.guard_level_floor * lev.max())
        h_lo, h_hi, s_min = c.guard_warm
        warm = cv2.inRange(hsv, np.array([h_lo, s_min, 0], np.uint8),
                           np.array([h_hi, 255, 255], np.uint8)).reshape(n, -1, W) > 0
        if self._paper_ref is None:
            self._paper_refs.append(float(warm.reshape(n, -1)[V >= lev[:, None]].mean()))
            if len(self._paper_refs) >= c.guard_ref_frames:
                self._paper_ref = float(np.median(self._paper_refs))
        warm_paper = self._paper_ref if self._paper_ref is not None else self._paper_refs[-1]
        paper = bands[..., 2] >= (c.guard_v_rel * lev.astype(float))[:, None, None]
        if self._sat_thr is not None:          # S14z: coloured ink is as bright as paper; it is line, not paper
            paper &= line.reshape(n, -1, W) == 0
        hue_ok = None
        if c.guard_paper_hue > 0 or c.line_hue_learnt > 0:
            if len(self._hue_refs) < c.guard_ref_frames:     # the same start-up frames as guard_warm_paper
                self._learn_board_hue(bands, paper & (line.reshape(n, -1, W) == 0))
            if c.guard_paper_hue > 0 and self.board_hue is not None:
                hue_ok = self._hue_ok(bands, lev)
                paper &= hue_ok
        zero = np.zeros((n, 1), np.int64)
        self._lat_cum = None
        if c.guard_lat_win > 0 and c.guard_warm_dark:   # S14y2: brightness against the lateral level
            thr = c.guard_v_rel * self._lateral_level(bands[..., 2], lev.astype(float))
            lat = bands[..., 2] >= thr[:, None, :]
            if self._sat_thr is not None:
                lat &= line.reshape(n, -1, W) == 0
            if hue_ok is not None:
                lat &= hue_ok
            self._lat_cum = np.concatenate([zero, np.cumsum(lat.sum(axis=1), axis=1)], axis=1)
            vfree = np.where(line.reshape(n, -1, W) == 0, bands[..., 2], 0).astype(np.int64)
            self._vsum_cum = np.concatenate([zero, np.cumsum(vfree.sum(axis=1), axis=1)], axis=1)
        self._bright_cum = (np.concatenate([zero, np.cumsum(paper.sum(axis=1), axis=1)], axis=1)
                            if c.guard_warm_dark else None)
        if warm_paper < c.guard_warm_paper:     # the paper itself is not warm: warm = floor / wood / skin
            paper &= ~warm
        self._guard_cum = (np.concatenate([zero, np.cumsum(paper.sum(axis=1), axis=1)], axis=1),
                           np.concatenate([zero, np.cumsum(np.count_nonzero(line.reshape(n, -1, W), axis=1),
                                                           axis=1)], axis=1))

    def _learn_board_hue(self, bands: np.ndarray, paper: np.ndarray) -> None:
        """S14y4: one start-up frame's board colour (paper pixels of the scan bands, line pixels left out):
        median S and the circular mean hue of the pixels within +-15 S of it. After guard_ref_frames
        frames: board_hue = their circular mean if the median S >= board_hue_min_s and the hue is in
        board_hue_h, else None (white board: nothing learnt)."""
        c = self.cfg
        H = bands[..., 0][paper][::4].astype(float)
        S = bands[..., 1][paper][::4].astype(float)
        if len(S):
            s_med = float(np.median(S))
            a = H[np.abs(S - s_med) <= 15] * (np.pi / 90.0)
            self._hue_refs.append((float(np.sin(a).mean()), float(np.cos(a).mean()), s_med) if len(a)
                                  else (0.0, 0.0, 0.0))
        else:
            self._hue_refs.append((0.0, 0.0, 0.0))
        if len(self._hue_refs) < c.guard_ref_frames:
            return
        r = np.array(self._hue_refs)
        h0 = (np.degrees(np.arctan2(r[:, 0].mean(), r[:, 1].mean())) / 2.0) % 180.0
        lo, hi = c.board_hue_h
        in_range = (lo <= h0 <= hi) if lo <= hi else (h0 >= lo or h0 <= hi)
        self.board_hue = float(h0) if np.median(r[:, 2]) >= c.board_hue_min_s and in_range else None

    def _hue_ok(self, bands: np.ndarray, lev: np.ndarray) -> np.ndarray:
        """S14y4 guard_paper_hue: (bands, rows, W) bool, hue within +- guard_paper_hue of the learnt board
        hue, or V at / above the band's level (glare), or a row beyond the nearest guard_hue_rows share."""
        c = self.cfg
        n = bands.shape[0]
        d = np.abs(bands[..., 0].astype(np.int16) - int(round(self.board_hue)))
        d = np.minimum(d, 180 - d)
        ok = (d <= c.guard_paper_hue) | (bands[..., 2] >= lev[:, None, None])
        k = max(1, int(round(c.guard_hue_rows * n)))
        if k < n:
            ok[k:] = True                       # scan rows are ordered near to far
        return ok

    def _lateral_level(self, V: np.ndarray, lev: np.ndarray) -> np.ndarray:
        """S14y2 guard_lat_win: per band and column, the paper level measured laterally: the guard_pct
        level of each column block, max (or the guard_lat_q quantile) over the blocks within +- guard_lat_win * w(y), clipped to
        [guard_lat_floor, 1] x the band level. V: (bands, band rows, W). Returns (bands, W)."""
        c = self.cfg
        n, r, W = V.shape
        B = c.guard_lat_blocks
        bw = W // B
        blk = V[:, :, :B * bw].reshape(n, r, B, bw).transpose(0, 2, 1, 3).reshape(n, B, r * bw)
        k = int(round(c.guard_pct / 100.0 * (r * bw - 1)))
        p = np.partition(blk, k, axis=2)[:, :, k].astype(float)
        half = np.ceil(c.guard_lat_win * self.widths / bw).astype(int)
        loc = np.empty((n, B))
        for i in range(n):
            h = int(half[i])
            pad = np.pad(p[i], h, mode="edge")
            win = np.lib.stride_tricks.sliding_window_view(pad, 2 * h + 1)
            loc[i] = win.max(axis=1) if c.guard_lat_q >= 1.0 else np.quantile(win, c.guard_lat_q, axis=1)
        loc = np.clip(loc, c.guard_lat_floor * lev[:, None], lev[:, None])
        out = np.repeat(loc, bw, axis=1)
        if out.shape[1] < W:
            out = np.concatenate([out, np.repeat(out[:, -1:], W - out.shape[1], axis=1)], axis=1)
        return out

    def _centre_on_paper(self, det: Detection) -> bool:
        """S13d-b: the road centre lies on the board. Over the scan rows where the fitted centre
        is inside the image, the windows +- guard_centre_win * w(y) around it (line pixels left
        out: the dash itself) must hold >= guard_centre_frac paper in total."""
        c = self.cfg
        pcum, lcum = self._guard_cum
        a, wy0 = det.width_model
        x = np.polyval(det.state.center_poly, self.rows.astype(float))
        hw = np.maximum(c.guard_centre_win * a * (self.rows - wy0), 2.0)
        inside = (x - hw >= 0) & (x + hw <= c.proc_w)
        if c.guard_rows < 1.0:
            inside &= np.arange(len(self.rows)) < max(1, int(round(c.guard_rows * len(self.rows))))
        if not inside.any():
            need = c.guard_need_view == "always" or (c.guard_need_view == "stop" and self.track_stopped)
            return not need                     # S14y2: no row to judge
        i = np.nonzero(inside)[0]
        top = self._board_top
        if c.guard_board_edge and top is not None:      # S14g8: the centre's near rows past the board's edge
            nr = i[:max(1, (len(i) + 1) // 2)]
            past = self.rows[nr] < top[np.clip(x[nr].astype(int), 0, len(top) - 1)]
            if 2 * int(past.sum()) > len(nr):
                return False
        lo, mid, hi = (x - hw)[i].astype(int), x[i].astype(int), (x + hw)[i].astype(int) + 1
        nb = self.band_idx.shape[1]

        def share(a0, a1, cum=pcum):
            free = nb * (a1 - a0) - (lcum[i, a1] - lcum[i, a0])
            return (cum[i, a1] - cum[i, a0]).sum() / max(int(free.sum()), 1)

        if c.guard_sides:
            return min(share(lo, mid), share(mid, hi)) >= c.guard_centre_frac
        if share(lo, hi) >= c.guard_centre_frac:
            return True
        if self._bright_cum is None:
            return False
        bc = self._bright_cum                   # S14y guard_warm_dark: brightness alone, row by row
        free = np.maximum(nb * (hi - lo) - (lcum[i, hi] - lcum[i, lo]), 1)
        ok = (bc[i, hi] - bc[i, lo]) / free >= c.guard_centre_frac
        near = i < max(1, int(round(c.guard_dark_rows * len(self.rows))))
        if ok[near].all() or self._lat_cum is None:
            return bool(ok[near].all())
        # S14y2 lateral level: a row dim only against its band's level (window light from one side) passes
        # against the local level, but only while the nearest judged rows pass the full paper test (band
        # level AND not warm): the car's near view is lit paper. Facing the floor the near rows are floor
        # too, and the 204940 floor is bright (~0.8 x paper) but warm on every row
        k = c.guard_lat_anchor
        if k > 0:
            near_paper = (pcum[i, hi] - pcum[i, lo]) / free >= c.guard_centre_frac
            if len(i) < k or i[k - 1] != k - 1 or not near_paper[:k].all():
                return False           # the nearest k SCAN rows (centre in view there), lit and not warm
        lc = self._lat_cum
        ok_lat = (lc[i, hi] - lc[i, lo]) / free >= c.guard_centre_frac
        if c.guard_lat_step > 0:
            # ... and only up to the first sharp drop along the centre (mean paper V of a row < step x the
            # row before): window light shades the paper gradually (093559: >= 0.86 row to row), the board's
            # edge is a step (204940 f992: paper 220 -> floor 145 = 0.66); no rescue from there on
            vs = self._vsum_cum
            mean_v = (vs[i, hi] - vs[i, lo]) / free
            drop = np.nonzero(mean_v[1:] < c.guard_lat_step * mean_v[:-1])[0]
            if len(drop):
                j = drop[0] + 1
                if c.guard_lat_far > 0 and i[j] >= c.guard_lat_far * len(self.rows):
                    near = near & (np.arange(len(i)) < j)   # the board's far edge: rows past it not judged
                else:
                    ok_lat[j:] = False
        return bool((ok | ok_lat)[near].all())

    def _mark_solid_cc(self, proc: np.ndarray, runs: list[np.ndarray], row, s, e) -> None:
        """dark_on_light run typing (S9c). On the paper mat the edge lines have paper on BOTH
        sides (a white margin outside the edge), so the side check types edges like dashes, and
        the scan-row linking of `_mark_solid` (vanishing-point prediction) breaks on curves.
        Instead the line mask of the whole scan region is split into connected components:
        a line drawn without a break is one component however it bends. A run's component
        that reaches `solid_rows` scan rows (starting within the `solid_near` nearest rows or
        running off the image, or twice as many anywhere) is a solid line, so an edge: I/U become C. A component on at
        most `dash_max_rows` scan rows is a dash candidate: a one-sided L/R stays, the rest is
        I. In between: U. Only relative cues (connectivity, scan-row count), no dash length or
        line width, so a hand-drawn mat with uneven dashes needs no constants."""
        c = self.cfg
        y0, y1 = int(self.band_idx.min()), int(self.band_idx.max()) + 1
        roi = self._roi_hsv if self._roi_hsv is not None else cv2.cvtColor(proc[y0:y1], cv2.COLOR_BGR2HSV)
        line = self._line_mask_roi(roi, y0)
        self._line_roi = line                           # S14z2 piece_ink: undilated line pixels
        if c.board_edge:
            self._board_top = self._board_edge(roi, line, y0)
        line = cv2.dilate(line, self._cc_kernel)        # bridge 1-px marker breaks
        _, lab, stats, cents = cv2.connectedComponentsWithStats(line, connectivity=8)
        self._cc = (lab, stats, cents, y0, np.zeros(len(stats), bool))   # for _dash_chain (S9d)
        if not len(s):
            return
        # component of each run: the label at its centre on its scan row (dilation covers it)
        ys = self.rows[row] - y0
        lab_run = lab[ys, ((s + e - 1) // 2).astype(int)]
        nlab = int(lab.max()) + 1
        # scan rows each component touches, nearest one
        rows_of = np.zeros((nlab, len(self.rows)), bool)
        rows_of[lab_run, row] = True
        count = rows_of.sum(axis=1)
        first = np.where(count > 0, rows_of.argmax(axis=1), len(self.rows))
        x0, w0, top, h0 = stats[:, 0], stats[:, 2], stats[:, 1], stats[:, 3]
        border = (x0 == 0) | (x0 + w0 >= c.proc_w) | (top + h0 >= y1 - y0)   # runs off the image
        solid = ((count >= c.solid_rows) & ((first < c.solid_near) | border)) | (count >= 2 * c.solid_rows)
        dash = (count <= c.dash_max_rows) & (count > 0)
        solid[0] = dash[0] = False                      # background
        self._cc = (lab, stats, cents, y0, solid)
        # retype every run at once (runs are in row order, like lab_run)
        t = np.concatenate([r[:, 2] for r in runs])
        sol, das = solid[lab_run], dash[lab_run]
        new = t.copy()
        new[sol & ((t == TYPE_I) | (t == TYPE_U))] = TYPE_C
        new[~sol & das & (t != TYPE_L) & (t != TYPE_R)] = TYPE_I
        new[~sol & ~das & (t == TYPE_I)] = TYPE_U
        k = 0
        for r in runs:
            r[:, 2] = new[k:k + len(r)]
            k += len(r)

    def _board_edge(self, roi: np.ndarray, line: np.ndarray, y0: int) -> np.ndarray:
        """S14g5 board_edge: per proc column, the image row where the board ends (rows above it are past
        the board's edge; y0 = the whole scan region is board, y0 + height = no board in that column).
        Half resolution, V smoothed across board_edge_blur columns (ink pixels left out and filled from the
        sides). Going up a column, row r is the first floor row when the brightest non-ink V of the
        board_edge_k rows from r up is < board_edge_drop x the mean non-ink V of the board_edge_ref rows
        just below r: a step that stays, against the paper right below it, so window light that shades the
        paper gradually moves the reference along and an ink line (left out) neither starts nor breaks it."""
        c = self.cfg
        sc = max(1, int(c.board_edge_scale))
        h, w = roi.shape[:2]
        hs, ws = h // sc, w // sc
        Vs = cv2.resize(cv2.extractChannel(roi, 2), (ws, hs), interpolation=cv2.INTER_AREA).astype(np.float32)
        Ls = cv2.resize(line, (ws, hs), interpolation=cv2.INTER_NEAREST)
        free = cv2.compare(cv2.dilate(Ls, self._edge_kernel), 0, cv2.CMP_EQ).astype(np.float32) * (1.0 / 255)
        bw = max(1, int(c.board_edge_blur))
        num = cv2.blur(Vs * free, (bw, 1), borderType=cv2.BORDER_REPLICATE)
        den = cv2.blur(free, (bw, 1), borderType=cv2.BORDER_REPLICATE)
        ok = den > 0.2
        okf = ok.astype(np.float32)
        Vh = num * okf / np.maximum(den, 1e-3)
        k, m = int(c.board_edge_k), int(c.board_edge_ref)
        # max of the k rows r-k+1 .. r (top-down index; ink rows are 0 = skipped)
        above = cv2.dilate(Vh, np.ones((k, 1), np.uint8), anchor=(0, k - 1), borderType=cv2.BORDER_CONSTANT,
                           borderValue=0)
        n_above = cv2.boxFilter(okf, -1, (1, k), anchor=(0, k - 1), normalize=False,
                                borderType=cv2.BORDER_CONSTANT)
        # sum / count of the m rows r+1 .. r+m below (rows past the bottom count as nothing)
        pad = np.zeros((m + 1, ws), np.float32)
        s_v = cv2.boxFilter(np.vstack([Vh, pad]), -1, (1, m), anchor=(0, 0), normalize=False,
                            borderType=cv2.BORDER_CONSTANT)[1:hs + 1]
        n_below = cv2.boxFilter(np.vstack([okf, pad]), -1, (1, m), anchor=(0, 0), normalize=False,
                                borderType=cv2.BORDER_CONSTANT)[1:hs + 1]
        cand = ok & (n_above >= max(2, k // 2)) & (n_below >= max(2, m // 2)) & (above * n_below < c.board_edge_drop * s_v)
        cand_b = cand[::-1]                                              # bottom-up
        anyc = cand_b.any(axis=0)
        top_s = np.where(anyc, hs - cand_b.argmax(axis=0), 0).astype(np.float32)   # first floor row + 1
        # a column that is mostly ink (a floor seam running up the image, a line seen along it) has nothing
        # to judge: it takes the edge of the nearest judged columns; then a running median across
        # board_edge_med columns (the board's edge is smooth, a narrow spike either way is noise)
        raw_top = top_s.copy()
        known = okf.mean(axis=0) >= 0.5
        if known.any() and not known.all():
            xs = np.arange(ws)
            top_s = np.interp(xs, xs[known], top_s[known]).astype(np.float32)
        hm = int(c.board_edge_med) // 2
        if hm > 0:
            win = np.lib.stride_tricks.sliding_window_view(np.pad(top_s, hm, mode="edge"), 2 * hm + 1)
            top_s = np.median(win, axis=1)
        top_s = np.round(top_s).astype(int)
        nb = max(1, min(int(c.board_edge_near), hs))
        cnt = okf[-nb:].sum(axis=0)
        lev = Vh[-nb:].sum(axis=0) / np.maximum(cnt, 1.0)
        glob = float(np.percentile(lev[cnt > 0], 90)) if (cnt > 0).any() else 0.0
        top_s = np.where((cnt > 0) & (lev < c.board_edge_col * glob), hs, top_s)    # bottom not paper: no board
        if c.board_edge_rel:                            # S14g7: bottom nearer this frame's floor level than its paper
            clear = anyc & (raw_top < hs) & (top_s > 0)    # own step, and the median keeps an edge there
            if clear.sum() >= max(1, int(c.board_edge_med)):
                xs_c = np.nonzero(clear)[0]
                rr = (raw_top[xs_c] - 1).astype(int)    # first floor row (top-down) of each clear column
                paper = np.median(s_v[rr, xs_c] / np.maximum(n_below[rr, xs_c], 1.0))
                s_a = cv2.boxFilter(Vh, -1, (1, k), anchor=(0, k - 1), normalize=False, borderType=cv2.BORDER_CONSTANT)
                floor = np.median(s_a[rr, xs_c] / np.maximum(n_above[rr, xs_c], 1.0))
                low = ~anyc & (cnt > 0) & (lev < 0.5 * (paper + floor))
                # only a run of such columns that borders the clear columns (within board_edge_blur): the floor
                # seen from the bottom continues the floor past the edge; a vignetted image corner is cut off
                # from it by board columns
                near_c = cv2.dilate(clear.astype(np.uint8)[None, :], np.ones((1, 2 * bw + 1), np.uint8))[0] > 0
                d = np.diff(np.concatenate([[0], low.astype(np.int8), [0]]))
                for a0, a1 in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]):
                    if near_c[max(0, a0 - 1)] or near_c[min(ws - 1, a1)]:
                        top_s[a0:a1] = hs
        # (a column whose nearest rows are all ink is board: a dash / line at the car)
        top = np.where(top_s >= hs, y0 + h, y0 + top_s * sc)
        out = np.repeat(top, sc)
        if len(out) < w:
            out = np.concatenate([out, np.full(w - len(out), out[-1])])
        return out[:w]

    def _mark_solid(self, runs: list[np.ndarray]) -> None:
        """Use the dash pattern. Runs are linked into segments over consecutive rows.
        A long segment starting near the car is a solid line (an edge): its I/U runs become C.
        Short segments that continue each other across 1-2 empty rows are dashes of the centre
        line: their L/R/U runs become I (asphalt colour beside a dash is not always reliable,
        e.g. a lighter lane patch). Curbs keep C: their red was found in _scan."""
        c = self.cfg
        xs = [r[:, 0].tolist() for r in runs]       # plain lists: per-element numpy indexing was most of the cost (S8c)
        ts = [r[:, 2].tolist() for r in runs]
        rows = self.rows.tolist()
        seg_of: list[list[int]] = [[] for _ in runs]
        segs: list[list[tuple[int, int]]] = []
        for i in range(len(runs)):
            link = [-1] * len(runs[i])
            if i > 0 and len(runs[i - 1]) and len(runs[i]):
                prev = runs[i - 1][:, 0]
                pred = c.vp_x + (prev - c.vp_x) * (self.rows[i] - c.vp_y) / (self.rows[i - 1] - c.vp_y)
                d = np.abs(pred[None, :] - runs[i][:, 0:1])
                j = d.argmin(axis=1)
                ok = d[np.arange(len(j)), j] <= 0.06 * self.widths[i] + 4
                link = [seg_of[i - 1][jj] if o else -1 for jj, o in zip(j.tolist(), ok.tolist())]
            for k, sid in enumerate(link):
                if sid < 0:
                    sid = len(segs)
                    segs.append([])
                seg_of[i].append(sid)
                segs[sid].append((i, k))
        zr = self.z_rows.tolist()

        def zspan(sg):
            return zr[sg[-1][0]] - zr[sg[0][0]]

        long_ = [len(sg) >= c.solid_rows and sg[0][0] < c.solid_near for sg in segs]
        # long in rows but short on the ground: one near dash or a short visible piece of an
        # edge (S8b). Asphalt on one side only somewhere along it (an L or R run) says edge;
        # otherwise it is ambiguous: I/U become U and the three-line model decides.
        one_sided = [any(ts[i][k] in (TYPE_L, TYPE_R) for i, k in sg) for sg in segs]
        solid = [lg and (zspan(sg) >= c.solid_min_z or os_) for lg, sg, os_ in zip(long_, segs, one_sided)]
        unsure = [lg and not so for lg, so in zip(long_, solid)]
        # dash groups: a short segment continues another one after a gap of 1-2 rows
        group = list(range(len(segs)))

        def root(a):
            while group[a] != a:
                group[a] = group[group[a]]
                a = group[a]
            return a

        def end_point(sg, at_row):
            (i1, k1), (i0, k0) = sg[-1], sg[max(len(sg) - 2, 0)]
            y1, x1 = rows[i1], xs[i1][k1]
            if i0 != i1:
                slope = (x1 - xs[i0][k0]) / (y1 - rows[i0])
            else:
                slope = (x1 - c.vp_x) / (y1 - c.vp_y)
            return x1 + slope * (rows[at_row] - y1)

        widths = self.widths.tolist()
        short = [b for b, sg in enumerate(segs)
                 if (len(sg) <= c.dash_max_rows or zspan(sg) <= c.dash_max_z) and not solid[b]]
        for b in short:
            i_b, k_b = segs[b][0]
            for a in short:
                i_a = segs[a][-1][0]
                if a == b or not (2 <= i_b - i_a <= 3):
                    continue
                if abs(end_point(segs[a], i_b) - xs[i_b][k_b]) <= 0.1 * widths[i_b] + 5:
                    group[root(b)] = root(a)
        short_set = set(short)
        n_in = {}
        for b in short:
            n_in[root(b)] = n_in.get(root(b), 0) + 1
        for sid, sg in enumerate(segs):
            for i, k in sg:
                t = ts[i][k]
                if solid[sid] and t in (TYPE_I, TYPE_U):
                    runs[i][k, 2] = TYPE_C
                elif unsure[sid] and t == TYPE_I:
                    runs[i][k, 2] = TYPE_U
                elif sid in short_set and n_in.get(root(sid), 0) >= 3 and t == TYPE_U:
                    runs[i][k, 2] = TYPE_I

    # ---------- step 3: candidates ----------
    def _candidates(self, runs: np.ndarray, w: float, prior_x: float):
        c = self.cfg
        if len(runs) == 0:
            return np.empty(0), np.empty(0), np.empty((0, 3), int)
        tol = c.match_tol * w + c.match_tol_px
        x, typ = runs[:, 0], runs[:, 2].astype(int)
        cand = (x[:, None] - OFFSETS[None, :] * w).ravel()        # every run as every line
        expected = cand[:, None] + OFFSETS[None, :] * w           # (C, 3)
        dist = np.abs(x[None, None, :] - expected[:, :, None])     # (C, 3, R)
        nearest = dist.argmin(axis=2)
        dmin = dist.min(axis=2)
        hit = dmin <= tol
        compat = TYPE_COMPAT[typ[nearest], np.arange(3)[None, :]]
        support = (hit * OFFSET_W[None, :] * compat * (1.0 - 0.5 * dmin / tol)).sum(axis=1)
        off = np.abs(x[None, :] - cand[:, None])
        inside = ((off > tol) & (off < w - tol)).sum(axis=1)
        far = np.clip(np.abs(cand - prior_x) / w - c.prior_free, 0.0, 1.5)
        cost = -support + c.inside_pen * inside + c.prior_gain * far
        order = np.argsort(cost)[: c.top_k]
        return cand[order], cost[order], np.where(hit, nearest, -1)[order]

    # ---------- step 4: dynamic programme over rows ----------
    def _choose(self, cands, costs, widths):
        """Pick one candidate per row (or skip rows) with second-order transitions: each path
        state carries the slope dx/dy of its recent steps, and the next row is predicted by
        extending that slope, so a line that bends hard on a sharp turn (far from converging to
        the vanishing point) is still followed. A young path has an unreliable slope (two noisy
        points close together can point anywhere), so its prediction is mixed with convergence
        towards the vanishing point, weight young_vp ** (points - 1); a path's first step uses
        convergence only. The tolerance grows with the slope, because a nearly horizontal line
        changes dx/dy fast. A capped step is a jump, not a continuation, so the slope restarts.

        All candidates are flattened; a row's predecessors (the max_skip + 1 rows before it)
        are then one contiguous slice, so each row is a single vectorised step."""
        c = self.cfg
        n = len(self.rows)
        sizes = np.array([len(cs) for cs in cands])
        off = np.concatenate([[0], np.cumsum(sizes)])
        N = int(off[-1])
        if N == 0:
            return []
        X = np.concatenate(cands).astype(float)
        row = np.repeat(np.arange(n), sizes)
        Y = self.rows[row].astype(float)
        best = np.empty(N)
        slope = np.zeros(N)
        npts = np.ones(N)
        back = np.full(N, -1)
        for i in range(n):
            lo_i, hi_i = off[i], off[i + 1]
            if lo_i == hi_i:
                continue
            start = costs[i] + c.skip_pen * i                            # path starts here
            p0 = off[max(0, i - c.max_skip - 1)]
            if p0 == lo_i:
                best[lo_i:hi_i] = start
                continue
            xp, yp, sp, a = X[p0:lo_i], Y[p0:lo_i], slope[p0:lo_i], c.young_vp ** (npts[p0:lo_i] - 1.0)
            yi, wi = float(self.rows[i]), float(widths[i])
            dy = yi - yp
            vp_pred = c.vp_x + (xp - c.vp_x) * (yi - c.vp_y) / (yp - c.vp_y)
            pred = a * vp_pred + (1.0 - a) * (xp + sp * dy)
            sig = c.trans_sigma * wi * (1.0 + c.slope_sigma * (1.0 - a) * np.abs(sp))
            xi = X[lo_i:hi_i]
            tr = np.minimum(((xi[:, None] - pred[None, :]) / sig[None, :]) ** 2, c.trans_cap)
            tot = tr + (best[p0:lo_i] + c.skip_pen * (i - row[p0:lo_i] - 1))[None, :]
            m = tot.argmin(axis=1)
            k = np.arange(len(m))
            via = tot[k, m] + costs[i]
            better = via < start
            best[lo_i:hi_i] = np.where(better, via, start)
            q = p0 + m                                                   # chosen predecessor
            seg = (xi - X[q]) / dy[m]
            prev = npts[q]
            new_slope = np.where(prev > 1, c.slope_blend * seg + (1 - c.slope_blend) * slope[q], seg)
            cont = tr[k, m] < c.trans_cap
            slope[lo_i:hi_i] = np.where(better, new_slope, 0.0)
            npts[lo_i:hi_i] = np.where(better & cont, prev + 1, 1.0)
            back[lo_i:hi_i] = np.where(better, q, -1)
        total = best + c.skip_pen * (n - 1 - row)
        e = int(total.argmin())
        if total[e] >= c.skip_pen * n:
            return []
        path = []
        while e >= 0:
            path.append((int(row[e]), int(e - off[row[e]])))
            e = int(back[e])
        return path[::-1]

    def _candidates_all(self, runs: list[np.ndarray], widths: np.ndarray, prior_x: np.ndarray):
        """`_candidates` for every row in one batch (S8c: the per-row calls were ~30% of the
        detector, all numpy call overhead). Rows are padded to the longest; a pad run sits far
        off the image, so it is never a hit, never the nearest run and never inside a lane.
        Same arithmetic per element as `_candidates`; the final argsort stays per row, so ties
        are broken exactly as before."""
        c = self.cfg
        n = len(runs)
        lens = np.array([len(r) for r in runs])
        rm = int(lens.max()) if n else 0
        if rm == 0:
            return [np.empty(0)] * n, [np.empty(0)] * n, [np.empty((0, 3), int)] * n
        x = np.full((n, rm), 1e9)
        typ = np.zeros((n, rm), int)
        valid = np.arange(rm)[None, :] < lens[:, None]
        allr = np.concatenate(runs)
        x[valid], typ[valid] = allr[:, 0], allr[:, 2].astype(int)
        w = np.asarray(widths, float)[:, None]                       # (n, 1)
        tol = c.match_tol * w + c.match_tol_px                       # (n, 1)
        cand = (x[:, :, None] - OFFSETS[None, None, :] * w[:, :, None]).reshape(n, -1)       # (n, C)
        expected = cand[:, :, None] + OFFSETS[None, None, :] * w[:, :, None]                 # (n, C, 3)
        dist = np.abs(x[:, None, None, :] - expected[:, :, :, None])                         # (n, C, 3, R)
        nearest = dist.argmin(axis=3)
        dmin = np.take_along_axis(dist, nearest[..., None], axis=3)[..., 0]
        tol3 = tol[:, :, None]
        hit = dmin <= tol3
        compat = TYPE_COMPAT[typ[np.arange(n)[:, None, None], nearest], np.arange(3)[None, None, :]]
        support = (hit * OFFSET_W[None, None, :] * compat * (1.0 - 0.5 * dmin / tol3)).sum(axis=2)
        off = np.abs(x[:, None, :] - cand[:, :, None])                                       # (n, C, R)
        inside = ((off > tol[:, :, None]) & (off < (w - tol)[:, :, None])).sum(axis=2)
        far = np.clip(np.abs(cand - prior_x[:, None]) / w - c.prior_free, 0.0, 1.5)
        cost = -support + c.inside_pen * inside + c.prior_gain * far
        hitn = np.where(hit, nearest, -1)
        cands, costs, matches = [], [], []
        for i in range(n):
            nc = 3 * lens[i]
            order = np.argsort(cost[i, :nc])[: c.top_k]
            cands.append(cand[i, order]), costs.append(cost[i, order]), matches.append(hitn[i, order])
        return cands, costs, matches

    def _pass(self, runs, widths, prior_x):
        cands, costs, matches = self._candidates_all(runs, widths, prior_x)
        return self._choose(cands, costs, widths), matches

    # ---------- step 2b: per-frame width scale by voting ----------
    def _vote_scale(self, runs: list[np.ndarray]) -> float | None:
        """Pairs of runs whose types fit (edge + centre, or edge + edge over two lanes) vote for
        distance / model width; the densest ratio wins. Camera pitch and roll change lane width
        in pixels a lot (up to ~40%), so this runs before the row-by-row choice.
        None = no usable vote (detect() then uses 1.0, or the width prior on dark_on_light)."""
        c = self.cfg
        lo, hi = c.width_slope_range
        # S8c: vectorised per row; pairs (a < b) and the two vote kinds keep the old loop order
        ia, ib, pw, start = [], [], [], 0
        for r, w in zip(runs, self.widths):
            n = len(r)
            if n >= 2:
                a, b = _pairs(n)
                ia.append(a + start), ib.append(b + start), pw.append(np.full(len(a), w))
            start += n
        if not ia:
            return None
        allr = np.concatenate(runs)
        ia, ib, pw = np.concatenate(ia), np.concatenate(ib), np.concatenate(pw)
        ta, tb = allr[ia, 2].astype(int), allr[ib, 2].astype(int)
        d = (allr[ib, 0] - allr[ia, 0]) / pw
        wt = np.maximum(VOTE_LEFT[ta] * VOTE_MID[tb], VOTE_MID[ta] * VOTE_RIGHT[tb])
        wt2 = VOTE_LEFT[ta] * VOTE_RIGHT[tb]
        d2 = d / 2
        keep = np.column_stack([(wt > 0) & (lo <= d) & (d <= hi), (wt2 > 0) & (lo <= d2) & (d2 <= hi)]).ravel()
        ratios = np.column_stack([d, d2]).ravel()[keep]
        weights = np.column_stack([wt, wt2]).ravel()[keep]
        if not len(ratios):
            return None
        grid = np.arange(lo, hi + 1e-9, 0.02)
        dens = (weights[None, :] * np.exp(-0.5 * ((grid[:, None] - ratios[None, :]) / 0.04) ** 2)).sum(axis=1)
        k = int(dens.argmax())
        if dens[k] < c.vote_min:
            return None
        near = np.abs(ratios - grid[k]) < 0.08
        return float(np.average(ratios[near], weights=weights[near]))

    # ---------- step 5: per-frame width ----------
    def _width_pairs(self, path, matches, runs) -> tuple[np.ndarray, np.ndarray]:
        """Rows where two lines were matched and the one-lane gap there (horizontal px)."""
        ys, ws = [], []
        for i, k in path:
            m, x = matches[i][k], runs[i][:, 0]
            if m[0] >= 0 and m[2] >= 0:
                ys.append(self.rows[i]), ws.append((x[m[2]] - x[m[0]]) / 2)
            elif m[1] >= 0 and m[0] >= 0:
                ys.append(self.rows[i]), ws.append(x[m[1]] - x[m[0]])
            elif m[1] >= 0 and m[2] >= 0:
                ys.append(self.rows[i]), ws.append(x[m[2]] - x[m[1]])
        return np.array(ys, float), np.array(ws, float)

    def _fit_width(self, ys: np.ndarray, ws: np.ndarray) -> tuple[float, float] | None:
        c = self.cfg
        if not len(ys):
            return None
        lo, hi = c.width_slope_range
        if len(ys) >= 3 and np.ptp(ys) >= 25:
            a, b = polyfit(ys, ws, 1)
            if lo * c.k_width <= a <= hi * c.k_width and abs(-b / a - c.vp_y) <= c.width_y0_tol:
                return float(a), float(-b / a)
        s = float(np.clip(np.median(ws / c.width_at(ys)), lo, hi))
        return s * c.k_width, c.vp_y

    def _refine_width(self, path, matches, runs) -> tuple[float, float] | None:
        return self._fit_width(*self._width_pairs(path, matches, runs))

    def _ground_width(self, det: Detection, ys: np.ndarray, ws: np.ndarray, iters: int = 2) -> tuple[float, float] | None:
        """Step 7: gaps * cos(psi), psi = heading of the centre line on the ground at that row,
        with the camera the current model implies; re-fitted, twice."""
        pts = det.center_pts
        strong = pts[pts[:, 2] > W_EDGE] if len(pts) else pts
        if len(strong) >= 3:     # S8d: single-edge points were placed with the horizontal-model
            pts = strong         #   camera (biased horizon on bends); keep them out of the heading
        if len(ys) < 3 or len(pts) < 3:
            return None
        model = det.width_model
        for _ in range(iters):
            cam = self.cam0.with_width_model(*model)
            X, Z = cam.to_ground(pts[:, 1], pts[:, 0])
            deg = 2 if fit_degree(pts[:, 0]) == 2 else 1
            p = polyfit(Z, X, deg, w=np.sqrt(pts[:, 2]))
            slope = np.polyval(np.polyder(p), cam.z_of_row(ys))
            new = self._fit_width(ys, ws / np.sqrt(1.0 + slope * slope))
            if new is None:
                return None
            model = new
        return model

    # ---------- public ----------
    def preprocess(self, frame: np.ndarray) -> np.ndarray:
        c = self.cfg
        if frame.shape[1] != c.proc_w or frame.shape[0] != c.proc_h:
            frame = cv2.resize(frame, (c.proc_w, c.proc_h), interpolation=cv2.INTER_AREA)
        return frame

    def detect(self, frame: np.ndarray, t: float = 0.0, prior: np.ndarray | None = None,
               width_prior: float | None = None) -> Detection:
        """`prior` is a centre polynomial x(y) (e.g. the filter's prediction); without one the
        detector assumes the camera is near the road centre, heading at the vanishing point.
        `width_prior` is the lane width (px) at `near_row` the filter tracks. dark_on_light only
        (S9c): a frame whose own width vote fails (one line in view) starts from it instead of
        k_width, so the width slope is learnt online (camera height and a hand-drawn lane width
        are unknown) rather than fixed per track. light_on_dark ignores it (dark-mat results
        unchanged)."""
        t0 = cv2.getTickCount()
        c = self.cfg
        self._hold_hits.append(0.0)                  # S14y10: this frame's vote (_hold_starts)
        runs = self._scan(self.preprocess(frame))
        if prior is None:
            prior_x = c.vp_x + (c.cam_x - c.vp_x) * (self.rows - c.vp_y) / (c.proc_h - c.vp_y)
        else:
            prior_x = np.polyval(prior, self.rows)
        if prior is None:
            self._prior_at = lambda y: c.vp_x + (c.cam_x - c.vp_x) * (y - c.vp_y) / (c.proc_h - c.vp_y)
        else:
            self._prior_at = lambda y: np.polyval(prior, y)
        scale = self._vote_scale(runs)
        if scale is None:
            scale = 1.0
            if width_prior and self._last_polarity == "dark_on_light":
                lo, hi = c.width_slope_range
                scale = float(np.clip(width_prior / (c.near_row - c.vp_y) / c.k_width, lo, hi))
        model = (c.k_width * scale, c.vp_y)
        path, matches = self._pass(runs, model[0] * (self.rows - model[1]), prior_x)
        refined = self._refine_width(path, matches, runs) if path else None
        if refined is not None and refined != model:
            model = refined
            path, matches = self._pass(runs, model[0] * (self.rows - model[1]), prior_x)
        det = Detection(rows=self.rows, runs=runs, width_model=model)
        if path:
            self._finish(det, path, matches, t)
            if det.state is not None and self._guard_cum is not None and not self._centre_on_paper(det):
                det.state = None                 # S13d-b: the centre lies off the paper (floor, feet)
                det.guard_dropped = True
                self.guard_drops += 1
            if det.state is not None:
                det.ground_width_model = self._ground_width(det, *self._width_pairs(path, matches, runs))
        det.ms = (cv2.getTickCount() - t0) * 1000.0 / cv2.getTickFrequency()
        return det

    # ---------- step 6a: centre points from one edge ----------
    def _edge_centre(self, pts: np.ndarray, edge: np.ndarray, o: int, model) -> list[tuple]:
        """Centre points for rows where only edge `o` (0 left, 2 right) was matched.
        The centre is one lane width from the edge along the GROUND normal (S8d). The old
        rule, edge +- w(y) along the image row, is right only where the road runs straight
        ahead; on a bend at heading psi the row gap is w / cos psi, so the centre sat
        0.2-0.8 lane widths too close to the edge and the filter walked off the road.

        The edge's matched points (all rows) go to the ground with this frame's camera and a
        robust X(Z) line is fitted (quadratic only with >= 6 points over >= 1 lane width of Z;
        straight beyond the seen Z range). The centre point is kept ON the same scan row (so it
        never lands behind the camera or off the image on a near-hairpin): for row distance Zr
        we look for the edge point Z' whose normal reaches Zr, i.e. Z' - sgn * s / n = Zr
        (3 fixed-point steps), and the centre is X = Xe + (f(Z') - f(Zr)) + sgn / n, anchored
        on the measured edge point. For a straight edge this is exactly Xe +- 1 / cos psi.
        The normal's sign comes from which edge it is, never from the fit: (+1, -s) / n for the
        left edge (road on its right), (-1, +s) / n for the right one; |s| <= tan 60 deg.
        Guards fall back to the row offset: < 4 edge points or < edge_min_zspan of Z span
        (a real frame with ~15 deg camera roll, 0467, has a short zig-zag edge that the
        flat-ground camera reads as a 60 deg heading)."""
        c = self.cfg
        a, y0 = model
        sgn = 1.0 if o == 0 else -1.0
        fallback = [(y, x + sgn * a * (y - y0), W_EDGE) for y, x in pts]
        if len(edge) < 4:
            return fallback
        cam = self.cam0.with_width_model(a, y0)
        X, Z = cam.to_ground(edge[:, 1], edge[:, 0])
        if not (np.isfinite(X).all() and np.isfinite(Z).all() and (Z > 0).all()) or np.ptp(Z) < c.edge_min_zspan:
            return fallback
        deg = 2 if len(Z) >= 6 and np.ptp(Z) >= 1.0 else 1
        p = robust_polyfit(Z, X, np.ones(len(Z)), deg, np.ones(len(Z)))
        dp = np.polyder(p)
        z0, z1 = Z.min(), Z.max()

        def f(z):            # edge X(Z), straight beyond the fitted range
            zc = np.clip(z, z0, z1)
            return np.polyval(p, zc) + np.polyval(dp, zc) * (z - zc)

        def slope(z):
            return np.clip(np.polyval(dp, np.clip(z, z0, z1)), -c.edge_max_slope, c.edge_max_slope)

        Xe, Zr = cam.to_ground(pts[:, 1], pts[:, 0])
        zq = Zr.copy()
        for _ in range(3):
            s = slope(zq)
            zq = Zr + sgn * s / np.sqrt(1.0 + s * s)
        s = slope(zq)
        Xc = Xe + (f(zq) - f(Zr)) + sgn / np.sqrt(1.0 + s * s)
        xc, _ = cam.to_image(Xc, Zr)
        return [(y, float(xi), W_EDGE) if np.isfinite(xi) else fb
                for (y, _x, _w), xi, fb in zip(fallback, xc, fallback)]

    # ---------- step 6 (dark_on_light): dash chain ----------
    def _dash_nodes(self, model) -> list[tuple]:
        """Dash components of the line mask (from `_mark_solid_cc`), measured ON THE GROUND with
        this frame's camera (S9d): the camera sits so low that a dash's length along the road is
        foreshortened below the marker stroke width, so image-space axes point across the road.
        Each node: (image y, image x, ground X, Z, unit axis uX, uZ, half length, aspect), ground
        in lane widths, axis and half length from the second moments of the component's pixels
        mapped to the ground. A dash is a component that is not a solid line and is at most
        `dash_max_len` lane widths long; a dash lying nearly along the scan rows is kept too (its
        runs there are too wide and were dropped). All components at once: one ground mapping of
        their pixels, per-label moments by bincount."""
        c = self.cfg
        lab, stats, cents, y0, solid = self._cc
        cam = self.cam0.with_width_model(*model)
        horizon = cam.horizon_y + 2.0
        a, wy0 = model
        bottom = stats[:, 1] + stats[:, 3] + y0
        if c.dash_piece_guard:                          # S14z2: pieces of a broken line are not dashes
            solid = solid | self._line_pieces(model)
        ok = (~solid & (stats[:, 4] >= c.dash_min_px) & (cents[:, 1] + y0 > horizon)
              # cheap bound first: wider in px than dash_max_len lane widths at its nearest row
              & (stats[:, 2] <= c.dash_max_len * a * (bottom - wy0) + 2))
        ok[0] = False
        if self._board_top is not None:                 # S14g5: a "dash" past the board's edge is floor
            cx = np.clip(cents[:, 0].astype(int), 0, len(self._board_top) - 1)
            past = ok & (cents[:, 1] + y0 < self._board_top[cx])
            self.edge_dropped = int(past.sum())
            ok &= ~past
        if not ok.any():
            return []
        # pixels of each kept component from its own bounding box (~1.8k px) instead of a mask
        # of the whole region (~95k px): same pixels, and per label in the same row-major order,
        # so the per-label bincount sums below are bit-identical (S9d follow-up, -0.5 ms)
        parts = []
        for i in np.nonzero(ok)[0]:
            bx, by, bw, bh = (int(v) for v in stats[i, :4])
            py, px = np.nonzero(lab[by:by + bh, bx:bx + bw] == i)
            parts.append((py + by, px + bx))
        ys = np.concatenate([p[0] for p in parts]) + y0
        xs = np.concatenate([p[1] for p in parts])
        keep = ys > horizon
        ys, xs = ys[keep], xs[keep]
        L = lab[ys - y0, xs]
        X, Z = cam.to_ground(xs.astype(float), ys.astype(float))
        n = len(stats)

        def tot(v):
            return np.bincount(L, weights=v, minlength=n)

        cnt = np.bincount(L, minlength=n).astype(float)
        m = np.maximum(cnt, 1.0)
        mx, mz = tot(X) / m, tot(Z) / m
        vxx, vzz, vxz = tot(X * X) / m - mx * mx, tot(Z * Z) / m - mz * mz, tot(X * Z) / m - mx * mz
        mid, rad = 0.5 * (vxx + vzz), np.sqrt(0.25 * (vxx - vzz) ** 2 + vxz * vxz)
        ev1, ev0 = mid + rad, mid - rad
        th = 0.5 * np.arctan2(2.0 * vxz, vxx - vzz)            # major axis angle
        half = 2.0 * np.sqrt(np.maximum(ev1, 0.0))              # ~ end of a uniform bar (sqrt 3 sd)
        aspect = np.sqrt(np.maximum(ev1, 1e-9) / np.maximum(ev0, 1e-9))
        good = ok & (cnt >= 3) & np.isfinite(mx) & np.isfinite(mz) & (2.0 * half <= c.dash_max_len)
        if c.dash_side_half > 0:                        # S14y7: specks at the image's side are not dashes
            side = (stats[:, 0] <= 1) | (stats[:, 0] + stats[:, 2] >= lab.shape[1] - 1)
            good &= ~side | (half >= c.dash_side_half)
        return [(float(cents[i, 1] + y0), float(cents[i, 0]), float(mx[i]), float(mz[i]),
                 float(np.cos(th[i])), float(np.sin(th[i])), float(half[i]), float(aspect[i]))
                for i in np.nonzero(good)[0]]

    def _dash_chain(self, model) -> list[tuple[float, float]]:
        """S9d: a chain of dash components, as centre points (each dash's centroid and
        both ends, image px). On the paper mat the dashes are found reliably (connected
        components), while on a hairpin the three-line model's best path follows the long solid
        edge (14 rows of support against 2-4 dash rows) and the centre it implies from that
        edge lands off the road. On the ground, dash B continues dash A when it is not nearer
        the car, the centroid gap is at most `dash_link` lane widths, the end-to-end gap is at
        least `dash_gap` x the mean dash length (a hand-drawn solid line breaks into pieces with
        tiny gaps), and the step runs along both dashes (within `dash_angle`; a blob-like dash,
        aspect < `dash_aspect`, has no reliable axis). In the image the step must not be flatter
        than `dash_flat` (x(y) cannot follow it; the mat's far side lies flat on the horizon).
        From each dash the longest chain is taken; a chain starts in the near half of the scan
        rows, and the start nearest the prior (the car's own lane) wins, `dash_len_w` per extra
        dash breaking near-ties: on a hairpin the return leg also starts near the car and can be
        the longer chain. [] when no chain has >= 2 dashes."""
        c = self.cfg
        nodes = sorted(self._dash_nodes(model), key=lambda nd: -nd[0])
        n = len(nodes)
        if n < 2:
            return []
        y, x, X, Z, u, v, h, asp = np.array(nodes).T
        # pairwise links i -> j (j later = not nearer), all at once
        dX, dZ = X[None, :] - X[:, None], Z[None, :] - Z[:, None]
        d = np.hypot(dX, dZ)
        dx, dy = x[None, :] - x[:, None], y[None, :] - y[:, None]
        sd = np.maximum(d, 1e-9)
        cosmax = np.cos(np.radians(c.dash_angle))
        along_i = (asp[:, None] < c.dash_aspect) | (np.abs(u[:, None] * dX + v[:, None] * dZ) / sd >= cosmax)
        along_j = (asp[None, :] < c.dash_aspect) | (np.abs(u[None, :] * dX + v[None, :] * dZ) / sd >= cosmax)
        link = (np.triu(np.ones((n, n), bool), 1) & (d >= 1e-6) & (d <= c.dash_link) & (dZ >= -0.1)
                & (d - h[:, None] - h[None, :] >= c.dash_gap * (h[:, None] + h[None, :]))
                & along_i)
        if c.dash_elbow > 0 and c.dash_next > 0:  # S14y9: the nearest dash ahead may be turned further (an elbow)
            near = np.where(link, d, np.inf).min(axis=1)[:, None]
            bent = (np.abs(u[None, :] * dX + v[None, :] * dZ) / sd >= np.cos(np.radians(c.dash_elbow))) & (d <= near)
            along_j = (along_j | bent) & (d <= c.dash_next * near)
        link &= along_j
        steep = -dy >= np.sin(np.radians(c.dash_flat)) * np.hypot(dx, dy)
        if c.dash_next > 0:                      # S14y7: the nearest continuation, too flat or not
            link &= d <= c.dash_next * np.where(link, d, np.inf).min(axis=1)[:, None]
        flat = link & ~steep if c.dash_turn else None
        if flat is not None and c.dash_tail_half > 0:    # S14y10: specks of a worn line are no turn
            big = h >= c.dash_tail_half
            flat &= big[:, None] & big[None, :]
        link &= steep
        start_ok = self._cut_solid_links(link, y, x, model, (u, v, h)) if c.dash_solid_guard else None
        if flat is not None and c.dash_solid_guard and flat.any():
            self._cut_solid_links(flat, y, x, model)
        length = np.ones(n)                      # longest path, index order = near to far
        follow = [-1] * n
        for i in range(n - 2, -1, -1):
            js = np.nonzero(link[i])[0]
            if len(js):
                j = int(js[length[js].argmax()])
                length[i], follow[i] = length[j] + 1, j
        a, y0 = model
        # the chain the car is on: the start nearest the prior wins (on a hairpin the return leg
        # also starts near the car and can be the longer chain); length only breaks near-ties
        off = np.abs(x - self._prior_at(y)) / np.maximum(a * (y - y0), 1.0)
        score = c.dash_len_w * length - off
        score[(length < 2) | (y < 0.5 * (self.rows[0] + self.rows[-1]))] = -np.inf
        if start_ok is not None:
            score[~start_ok] = -np.inf
        i = int(score.argmax())
        if not np.isfinite(score[i]) or length[i] < 2:
            if flat is None:
                return []
            # S14y9: no steep chain: the start dash nearest the prior that has a flat continuation
            score = np.where(flat.any(axis=1) & (y >= 0.5 * (self.rows[0] + self.rows[-1])), -off, -np.inf)
            if start_ok is not None:
                score[~start_ok] = -np.inf
            i = int(score.argmax())
            if not np.isfinite(score[i]):
                return []
        idx = []
        while i >= 0:
            idx.append(i)
            i = follow[i]
        if flat is not None:
            self._turn_tail = self._flat_tail(idx[-1], self._no_turn_back(idx, flat, dX, dZ), y, x, d)
        if c.chain_pink > 0 and self._off_board(idx, y, x, model):
            self.chain_drop, self._turn_tail = True, None
            return []
        idx = np.array(idx)
        hu, hv = (u * h)[idx], (v * h)[idx]
        ex, ey = self.cam0.with_width_model(*model).to_image(
            np.concatenate([X[idx] + hu, X[idx] - hu]), np.concatenate([Z[idx] + hv, Z[idx] - hv]))
        ok = np.isfinite(ex) & np.isfinite(ey)
        self._chain_n, self._chain_owner = len(idx), np.tile(np.arange(len(idx)), 2)[ok]   # for _fit_chain
        return list(zip(y[idx].tolist(), x[idx].tolist())) + list(zip(ey[ok].tolist(), ex[ok].tolist()))

    def _off_board(self, idx: list[int], y: np.ndarray, x: np.ndarray, model) -> bool:
        """S14y14 chain_pink: a dash of the chain (node indices) lies off the board and fewer than 2 of all its dashes on it."""
        share = self._board_shares(y[idx], x[idx], model)
        if share is None:
            return False
        on = share >= self.cfg.chain_pink
        return bool(not on.all() and on.sum() < 2)

    def _board_shares(self, y: np.ndarray, x: np.ndarray, model) -> np.ndarray | None:
        """S14y14: per point, the share of board-coloured pixels in a window of +- 0.15 lane widths x +- 6 rows around it,
        line pixels left out (0 when nothing else is left). Board colour = this frame's own near rows, where they have the learnt hue; None when
        no hue is learnt (white board) or the near rows are not board (nothing to compare with)."""
        roi = self._roi_hsv
        if roi is None or self.board_hue is None:
            return None
        y0 = int(self.band_idx.min())
        near = roi[-55::3, 40:-40:3].reshape(-1, 3).astype(np.int16)
        d = np.abs(near[:, 0] - self.board_hue)
        near = near[(np.minimum(d, 180 - d) <= 15) & (near[:, 1] >= self.cfg.board_hue_min_s)]
        if len(near) < 300:
            return None
        h0, s0 = np.median((near[:, 0] + 90) % 180), np.median(near[:, 1])      # + 90: pink lies at the hue's wrap
        a, wy0 = model
        out = np.ones(len(y))
        for i, (yi, xi) in enumerate(zip(y, x)):
            hw, r, cx = int(max(0.15 * a * (yi - wy0), 8)), int(yi) - y0, int(xi)
            win = slice(max(0, r - 6), r + 7), slice(max(0, cx - hw), cx + hw + 1)
            w = roi[win][self._line_roi[win] == 0].astype(np.int16)
            out[i] = ((w[:, 1] >= 0.5 * s0) & (np.abs((w[:, 0] + 90) % 180 - h0) <= 12)).mean() if len(w) else 0.0
        return out

    @staticmethod
    def _no_turn_back(idx: list[int], flat: np.ndarray, dX: np.ndarray, dZ: np.ndarray) -> np.ndarray:
        """S14y9: the flat steps from the chain's last dash without those that turn back (> 90 deg on the ground against
        the chain's last steep step): a pen smear beside the next dash made a left bend end in a right turn (white
        board 225643 f834, f1554: far row -1.3 -> +1.8, the filter dropped the frame)."""
        if len(idx) < 2:
            return flat
        a, b = idx[-2], idx[-1]
        flat = flat.copy()
        flat[b] &= dX[a, b] * dX[b] + dZ[a, b] * dZ[b] > 0
        return flat

    @staticmethod
    def _flat_tail(i: int, flat: np.ndarray, y: np.ndarray, x: np.ndarray, d: np.ndarray) -> tuple | None:
        """S14y9: (image y, x of the chain's last steep dash, side +1 right / -1 left, dashes past it) when the
        chain goes on from dash i with steps too flat for x(y); None when it simply ends there."""
        y0, x0, side, n = float(y[i]), float(x[i]), 0.0, 0
        while True:
            js = np.nonzero(flat[i])[0]
            js = js[(np.sign(x[js] - x[i]) == side) | (side == 0.0)]
            if not len(js):
                return (y0, x0, side, n) if n and side else None
            j = int(js[d[i, js].argmin()])
            side, i, n = side or float(np.sign(x[j] - x[i])), j, n + 1

    def _turn_poly(self, poly: np.ndarray, chain: list[tuple[float, float]]) -> np.ndarray:
        """S14y9: `poly` up to the chain's last steep dash, then on toward the turn at the dash_flat slope, as the
        parabola through the three rows the filter and PD read. The near row is read along the nearest dash itself:
        below an elbow the parabola swings back (f1499: 0.4 lane widths off at the near row)."""
        c = self.cfg
        ye, _xe, side, _n = self._turn_tail
        ys = np.array([c.near_row, c.mid_row, c.far_row], float)
        yb = min(ye, c.near_row)                         # a dash below the near row: turn from the near row on
        xs = np.polyval(poly, np.maximum(ys, yb)) + side * np.maximum(yb - ys, 0.0) / np.tan(np.radians(c.dash_flat))
        n = self._chain_n
        p0 = np.array([chain[0]] + [chain[n + k] for k in np.nonzero(self._chain_owner == 0)[0]])
        top, low = p0[p0[:, 0].argmin()], p0[p0[:, 0].argmax()]
        dy, dx = low - top
        if dy > abs(dx) * np.tan(np.radians(c.dash_flat)):
            xs[0] = low[1] + dx / dy * (c.near_row - low[0])
        elif low[0] < c.near_row:                        # it lies flat: no direction to extend it in
            xs[0] = low[1]
        return np.polyfit(ys, xs, 2)

    def _fit_chain(self, chain: list[tuple[float, float]], w_at, model) -> tuple[np.ndarray, np.ndarray]:
        """S14y7: (centre points, polynomial) of a dash chain with every used point within `chain_fit_tol` of the
        curve on the ground. `chain` is `_dash_chain`'s list: n centroids near to far, then their ends
        (`_chain_owner` = the dash of each end; ends off the image plane are missing). Far dashes are dropped one
        by one; the nearest dash alone always stands."""
        c = self.cfg
        pts = np.array([(y, x, W_CENTRE) for y, x in chain], float).reshape(-1, 3)
        n = self._chain_n
        owner = np.concatenate([np.arange(n), self._chain_owner]).astype(int)
        cam = self.cam0.with_width_model(*model)
        vp = (c.vp_x, c.vp_y)
        for k in range(n, 0, -1):
            use = pts[owner < k]
            p = _fit(use, w_at, vp)
            if k == 1:
                break
            ys = np.linspace(use[:, 0].min(), use[:, 0].max(), 60)
            X, Z = cam.to_ground(np.polyval(p, ys), ys)
            Xp, Zp = cam.to_ground(use[:, 1], use[:, 0])
            if np.hypot(Xp[:, None] - X, Zp[:, None] - Z).min(axis=1).max() <= c.chain_fit_tol:
                break
        return use, p

    def _line_pieces(self, model) -> np.ndarray:
        """S14z2: components that are pieces of a broken line, per label. Grown from the line components
        (solid, or wider in px than `dash_max_len` lane widths at their nearest row, as S14v): a piece of at
        least `dash_min_px` joins when its nearest pixel lies within `piece_gap` lane widths (ground) of a line
        pixel that ends the line there (the line's pixels within `piece_win` px lie on the far side) and the
        step from that end to the piece's centroid runs along the line's end direction (`piece_angle`). Added
        pieces grow it further, so a chain of fragments along a far edge is caught (231738 f670: a solid
        line then five pieces 4-35 px long with 3-17 px gaps). A centre dash beside a line is across its
        direction; a centre line has no line component to start from. Cached per frame."""
        c = self.cfg
        cc = self._cc
        key = (float(model[0]), float(model[1]))
        if getattr(self, "_pieces_cc", None) is cc and self._pieces_key == key:
            return self._pieces
        lab, stats, cents, y0, solid = cc
        a, wy0 = model
        n = len(stats)
        bottom = stats[:, 1] + stats[:, 3] + y0
        grown = solid | (stats[:, 2] > c.dash_max_len * a * (bottom - wy0) + 2)
        grown[0] = False
        piece = np.zeros(n, bool)
        self._piece_from = {}                           # piece label -> the line label it continues
        cand = ~grown & (stats[:, 4] >= c.dash_min_px)
        cand[0] = False
        ink = getattr(self, "_ink_roi", None) if c.piece_ink > 0 else None
        if c.piece_ink > 0:                             # coloured pieces only (black lines unchanged)
            if ink is None or ink.shape != lab.shape:
                cand[:] = False                         # no ink mask this frame
            elif cand.any():                            # share of ink among the drawn (undilated) pixels
                n_ink = np.bincount(lab[ink > 0], minlength=n)
                n_drawn = np.bincount(lab[self._line_roi > 0], minlength=n)
                cand &= n_ink >= c.piece_ink * np.maximum(n_drawn, 1)
            ink = None                                  # judged here for every component
        if grown.any() and cand.any():
            h, w = lab.shape
            # px bound: a ground gap of piece_gap is widest in px across the road (a w(y) per lane width)
            bound = c.piece_gap * a * np.maximum(bottom - wy0, 1.0) + 1.5
            gl = np.nonzero(grown)[0]
            x0s, y0s = stats[:, 0], stats[:, 1]
            x1s, y1s = x0s + stats[:, 2] - 1, y0s + stats[:, 3] - 1

            def box_gap(k, ls):                         # bbox to bbox gap (px), a lower bound on the pixel gap
                gx = np.maximum(0, np.maximum(x0s[ls] - x1s[k], x0s[k] - x1s[ls]))
                gy = np.maximum(0, np.maximum(y0s[ls] - y1s[k], y0s[k] - y1s[ls]))
                return np.hypot(gx, gy)
            ci = np.nonzero(cand)[0]                     # bbox gap of every candidate to every line component
            gx = np.maximum(0, np.maximum(x0s[gl][None, :] - x1s[ci][:, None], x0s[ci][:, None] - x1s[gl][None, :]))
            gy = np.maximum(0, np.maximum(y0s[gl][None, :] - y1s[ci][:, None], y0s[ci][:, None] - y1s[gl][None, :]))
            near0 = [int(i) for i in ci[np.hypot(gx, gy).min(axis=1) <= bound[ci]]]
            if not near0:
                self._pieces_cc, self._pieces_key, self._pieces = cc, key, piece
                return piece
            gmask = np.zeros(lab.shape, bool)
            for L in gl:                                # line pixels, from each line component's bbox
                sl = (slice(y0s[L], y1s[L] + 1), slice(x0s[L], x1s[L] + 1))
                gmask[sl] |= lab[sl] == L
            H = self.cam0.with_width_model(*model).H_i2g
            cosmax = np.cos(np.radians(c.piece_angle))
            r = int(c.piece_win)
            pix = {}                                    # candidate -> its pixels (roi coords) or None, lazily

            def pixels(i):
                if i not in pix:
                    bx, by, bw, bh = (int(v) for v in stats[i, :4])
                    own = lab[by:by + bh, bx:bx + bw] == i
                    pix[i] = None
                    if ink is not None:                 # share of coloured ink among the drawn pixels
                        drawn = own & (self._line_roi[by:by + bh, bx:bx + bw] > 0)
                        if (ink[by:by + bh, bx:bx + bw][drawn] > 0).sum() < c.piece_ink * max(int(drawn.sum()), 1):
                            cand[i] = False
                            return None
                    py, px = np.nonzero(own)
                    pix[i] = (py + by, px + bx)
                return pix[i]

            def nearest(i):                             # (px gap, piece pixel y, x) to the line, in a window
                pp = pixels(i)
                if pp is None:
                    return None
                py, px = pp
                m = int(np.ceil(bound[i])) + 2
                ya, yb = max(y0s[i] - m, 0), min(y1s[i] + m + 1, h)
                xa, xb = max(x0s[i] - m, 0), min(x1s[i] + m + 1, w)
                win = gmask[ya:yb, xa:xb]
                if not win.any():
                    return None
                dist = cv2.distanceTransform((~win).astype(np.uint8), cv2.DIST_L2, 3)
                dv = dist[py - ya, px - xa]
                k = int(np.argmin(dv))
                return float(dv[k]), int(py[k]), int(px[k])

            def ground(xs, ys):
                xs, ys = np.asarray(xs, float), np.asarray(ys, float) + y0
                ww = H[2, 0] * xs + H[2, 1] * ys + H[2, 2]
                return (H[0, 0] * xs + H[0, 1] * ys + H[0, 2]) / ww, (H[1, 0] * xs + H[1, 1] * ys + H[1, 2]) / ww

            best = {}                                   # candidate -> (px gap, nearest pixel y, x)
            for i in near0:
                b = nearest(i)
                if b is not None:
                    best[i] = b
            todo = {i for i, b in best.items() if b[0] <= bound[i]}
            while todo:
                i = min(todo, key=lambda k: (best[k][0], k))
                todo.discard(i)
                py, px = pix[i]
                d, sy, sx = best[i]
                rad = int(np.ceil(d)) + r + 1
                ya, yb, xa, xb = max(sy - rad, 0), min(sy + rad + 1, h), max(sx - rad, 0), min(sx + rad + 1, w)
                qy, qx = np.nonzero(gmask[ya:yb, xa:xb])
                if not len(qy):
                    continue
                qy, qx = qy + ya, qx + xa
                j = int(np.argmin((qy - sy) ** 2 + (qx - sx) ** 2))
                ey, ex = qy[j], qx[j]                           # the line pixel nearest the piece
                X, Z = ground([sx, ex], [sy, ey])
                if not np.hypot(X[1] - X[0], Z[1] - Z[0]) <= c.piece_gap:
                    continue
                m = (qy - ey) ** 2 + (qx - ex) ** 2 <= r * r         # the line's end around that pixel
                if m.sum() < 4:
                    continue
                ly, lx = qy[m] - ey, qx[m] - ex
                dy, dx = cents[i, 1] - ey, cents[i, 0] - ex           # line end -> piece centroid
                dn = np.hypot(dx, dy)
                if dn < 1e-6 or (ly.mean() * dy + lx.mean() * dx) > 0:
                    continue                                        # the line goes on toward the piece: beside it
                _ev, evec = np.linalg.eigh(np.cov(np.vstack([lx, ly]).astype(float)))
                tx, ty = evec[:, 1]
                if abs(tx * dx + ty * dy) / dn < cosmax:
                    continue
                if len(px) >= 4:                                # an elongated piece must run along the line too
                    pv, pvec = np.linalg.eigh(np.cov(np.vstack([px, py]).astype(float)))
                    if (np.sqrt(max(pv[1], 1e-9) / max(pv[0], 1e-9)) >= c.dash_aspect
                            and abs(pvec[0, 1] * tx + pvec[1, 1] * ty) < cosmax):
                        continue                                    # a dash hanging off the line, across it
                grown[i] = piece[i] = True
                self._piece_from[i] = int(lab[ey, ex])
                gmask[py, px] = True
                # the new piece is a line end too: candidates near it get a new nearest pixel (to its pixels)
                ii = np.array([i])
                for k in np.nonzero(cand & ~grown)[0]:
                    k = int(k)
                    if box_gap(k, ii)[0] > bound[k]:
                        continue
                    pk = pixels(k)
                    if pk is None:
                        continue
                    ky, kx = pk
                    d2 = (ky[:, None] - py[None, :]) ** 2 + (kx[:, None] - px[None, :]) ** 2
                    q = int(np.argmin(d2.min(axis=1)))
                    dk = float(np.sqrt(d2[q].min()))
                    if dk < best.get(k, (np.inf,))[0]:
                        best[k] = (dk, int(ky[q]), int(kx[q]))
                        if dk <= bound[k]:
                            todo.add(k)
        if c.piece_ahead > 0 and piece.any():         # S14g3: only pieces straight ahead count
            ip = np.nonzero(piece)[0]
            X, _Z = self.cam0.with_width_model(*model).to_ground(cents[ip, 0].astype(float),
                                                                 cents[ip, 1].astype(float) + y0)
            piece = piece.copy()
            piece[ip[~(np.abs(X) <= c.piece_ahead)]] = False
        self._pieces_cc, self._pieces_key, self._pieces = cc, key, piece
        return piece

    def _cut_solid_links(self, link: np.ndarray, y: np.ndarray, x: np.ndarray, model, dash=None) -> np.ndarray:
        """S14v: drop every link i -> j whose straight image segment (centroid to centroid) touches
        a pixel of a line component: a solid one, or one wider in px than `dash_max_len` lane widths
        at its nearest row (too long for a dash; the outer line seen nearly along the scan rows
        touches only 2-3 of them, so it is not typed solid, 225805 f1496). Straight ground lines stay
        straight in the image, and the chord between two consecutive centre dashes stays inside the
        road (a lane width from either edge), so only a link that jumps over a line is cut.
        Returns which dashes may START a chain: the segment from the camera (image bottom, cam_x)
        to the dash crosses no such line either (car past the outer line, chain wholly beyond it,
        f1506). Sampled every pixel along the longer axis, only inside the scan region.
        `dash` (the dashes' ground axis u, v and half length h): S14y10 hold_start_votes may let a refused one start."""
        c = self.cfg
        lab, stats, _cents, y0, solid = self._cc
        a, wy0 = model
        bottom = stats[:, 1] + stats[:, 3] + y0
        block = solid | (stats[:, 2] > c.dash_max_len * a * (bottom - wy0) + 2)
        if c.dash_piece_guard:
            block |= self._line_pieces(model)
        block[0] = False                                # background
        if not block.any():
            return np.ones(len(y), bool)
        h, w = lab.shape
        # every segment at once: the links, then camera -> each dash
        li, lj = np.nonzero(link)
        cy, cx = float(c.proc_h - 1), float(c.cam_x)
        ya = np.concatenate([y[li], np.full(len(y), cy)])
        xa = np.concatenate([x[li], np.full(len(y), cx)])
        yb, xb = np.concatenate([y[lj], y]), np.concatenate([x[lj], x])
        m = np.ceil(np.maximum(np.abs(xb - xa), np.abs(yb - ya))).astype(int) + 1
        seg = np.repeat(np.arange(len(m)), m)
        tt = (np.arange(int(m.sum())) - np.repeat(np.cumsum(m) - m, m)) / np.repeat(np.maximum(m - 1, 1), m)
        yy = np.round(ya[seg] + tt * (yb - ya)[seg]).astype(int) - y0
        xx = np.round(xa[seg] + tt * (xb - xa)[seg]).astype(int)
        inside = (yy >= 0) & (yy < h) & (xx >= 0) & (xx < w)
        hit = np.zeros(len(m), bool)
        hit[seg[inside][block[lab[yy[inside], xx[inside]]]]] = True
        link[li[hit[:len(li)]], lj[hit[:len(li)]]] = False
        ok = ~hit[len(li):]
        if c.hold_start_votes > 0 and dash is not None and self.hold_turn != 0 and self.stable_width and not ok.all():
            ok |= self._hold_starts(~ok, y, x, model, *dash)
        return ok

    def _hold_starts(self, refused: np.ndarray, y, x, model, u, v, h) -> np.ndarray:
        """S14y10: which refused dashes are the dashes of the lane the running hold turns to (see hold_start_votes):
        on the turn side of the nearest solid line, one lane from it, parallel, of a dash's length, near. None
        until `hold_start_votes` of the last 3 frames (this one included) had such a dash."""
        c = self.cfg
        lab, _stats, _cents, y0, solid = self._cc
        none = np.zeros(len(y), bool)
        a = self.stable_width / (c.near_row - c.vp_y)
        cam = self.cam0.with_width_model(a, c.vp_y)
        half = h * model[0] / a                         # measured with this frame's width -> stable lane widths
        X, Z = cam.to_ground(x, y)
        cand = np.nonzero(refused & (half >= c.hold_start_half[0]) & (half <= c.hold_start_half[1])
                          & (Z > 0) & (Z <= c.hold_start_z))[0]
        if not len(cand):
            return none
        ys, xs = np.nonzero(solid[lab])
        step = max(1, len(ys) // 4000)
        ys, xs = ys[::step], xs[::step]
        lx, lz = cam.to_ground(xs.astype(float), (ys + y0).astype(float))
        near = np.isfinite(lx) & np.isfinite(lz) & (lz > 0) & (lz < 3.0)
        P, of = np.column_stack([lx, lz])[near], lab[ys, xs][near]
        if not len(P):
            return none
        fits = none.copy()
        for k in cand:
            d = np.hypot(P[:, 0] - X[k], P[:, 1] - Z[k])
            j = int(d.argmin())
            if not c.hold_start_dist[0] <= d[j] <= c.hold_start_dist[1]:
                continue
            Q = P[of == of[j]]                          # the line's direction beside the dash: its pixels around there
            e = np.hypot(Q[:, 0] - P[j, 0], Q[:, 1] - P[j, 1])
            Q = Q[np.argsort(e)[:max(12, int((e < 0.35).sum()))]]
            tx, tz = np.linalg.svd(Q - Q.mean(axis=0), full_matrices=False)[2][0]
            if tz < 0:
                tx, tz = -tx, -tz
            if tz < 0.3 or abs(u[k] * tx + v[k] * tz) < c.hold_start_cos:    # a line straight across has no left / right
                continue
            fits[k] = np.sign((X[k] - P[j, 0]) * tz - (Z[k] - P[j, 1]) * tx) == self.hold_turn
        if fits.any():
            self._hold_hits[-1] = self.hold_turn
        return fits if sum(s == self.hold_turn for s in self._hold_hits) >= c.hold_start_votes else none

    # ---------- step 6: points, fit, LaneState ----------
    def _finish(self, det: Detection, path, matches, t: float) -> None:
        c = self.cfg
        a, y0 = det.width_model
        w_at = lambda y: a * (np.asarray(y, float) - y0)  # noqa: E731
        lines: list[list] = [[], [], []]
        centre = []
        single: list[list] = [[], [], []]       # rows where only this edge was seen
        for i, k in path:
            y, m, xr = self.rows[i], matches[i][k], det.runs[i][:, 0]
            xs = [xr[m[o]] if m[o] >= 0 else None for o in range(3)]
            for o in range(3):
                if xs[o] is not None:
                    lines[o].append((y, xs[o]))
            if xs[1] is not None:
                centre.append((y, xs[1], W_CENTRE))
            elif xs[0] is not None and xs[2] is not None:
                centre.append((y, (xs[0] + xs[2]) / 2, W_PAIR))
            elif xs[0] is not None:
                single[0].append((y, xs[0]))
            elif xs[2] is not None:
                single[2].append((y, xs[2]))
        det.line_pts = tuple(np.array(p, float).reshape(-1, 2) for p in lines)
        self._turn_tail, self.chain_drop = None, False
        chain = self._dash_chain(det.width_model) if (self._last_polarity == "dark_on_light"
                                                      and c.dash_chain) else []
        det.chain_drop = self.chain_drop
        if self.chain_drop:
            return                                       # S14y14: only off-board dashes: no centre to trust
        if not chain and self._edge_step is not None and self._edge_step < c.blur_min_edge:
            return                                       # S14y7: blurred and no dash seen: no centre to trust
        if chain:
            # S9d: the dashes ARE the road centre. Edge-derived points are left out: on a hairpin
            # they land off the road, and the fit extrapolates the chain better (eval_paper).
            centre = [(y, x, W_CENTRE) for y, x in chain]
        else:
            for o in (0, 2):
                if single[o]:
                    centre += self._edge_centre(np.array(single[o], float), det.line_pts[o], o, det.width_model)
        det.center_pts = np.array(centre, float).reshape(-1, 3)
        if len(det.center_pts) == 0:
            return
        vp = (c.vp_x, c.vp_y)
        fit_pts = det.center_pts
        if self._last_polarity == "dark_on_light" and c.indirect_w < 1.0 and                 int((fit_pts[:, 2] == W_CENTRE).sum()) >= 3:
            # hand-drawn: the two lanes differ in width, so an edge midpoint or edge + w is off
            # the dashed line by several % of w; with >= 3 dash points they only fill gaps
            fit_pts = fit_pts.copy()
            fit_pts[fit_pts[:, 2] != W_CENTRE, 2] *= c.indirect_w
        if chain and c.chain_fit_tol > 0:
            det.center_pts, cpoly = self._fit_chain(chain, w_at, det.width_model)
        else:
            cpoly = _fit(fit_pts, w_at, vp)
        tail = self._turn_tail if chain else None
        if tail is not None and tail[0] > c.far_row:
            cpoly = self._turn_poly(cpoly, chain)
        edge = [_fit(np.column_stack([p, np.ones(len(p))]), w_at, vp) if len(p) >= 3 and o != 1 else None
                for o, p in enumerate(det.line_pts)]     # edges only: the centre line's own fit was unused
        wts = det.center_pts[:, 2]
        n_direct = int((wts == W_CENTRE).sum())
        if n_direct >= 3:
            tier = 0
        elif len(wts) >= 2:
            tier = 1
        else:
            tier = 2
        y_span = np.ptp(det.center_pts[:, 0]) / (self.rows[0] - self.rows[-1])
        conf = float(np.clip(wts.sum() / (0.5 * len(self.rows)), 0, 1) * (0.5 + 0.5 * y_span))
        if tail is not None:                             # S14y9: the dashes past the steep part count as well
            n_pts = wts.sum() + 3 * tail[3]
            y_span = min((max(tail[0], det.center_pts[:, 0].max()) - c.far_row) / (self.rows[0] - self.rows[-1]), 1.0)
            conf = max(conf, float(np.clip(n_pts / (0.5 * len(self.rows)), 0, 1) * (0.5 + 0.5 * max(y_span, 0.0))))
        width_near = float(w_at(c.near_row))
        lat, head, kap = describe_poly(cpoly, c.near_row, c.mid_row, c.far_row, c.cam_x, width_near, w_at)
        det.state = LaneState(
            t=t, center_poly=cpoly, left_poly=edge[0], right_poly=edge[2], lane_width=width_near,
            lateral_err=lat, heading_err=head, curvature_ahead=kap,
            visible=tuple(len(p) > 0 for p in det.line_pts),
            fallback_tier=tier, confidence=conf,
        )
