# S14y3: pink corrugated-plastic race board: what must change (offline research)

Date: 2026-12-10 (overnight, no car). Inputs: the lecturer's two phone photos (`races/boards/pink_top.jpg`,
`pink_desk.jpg`, local, not committed), the S14y2 / S15d results, `lane_detector.py` (`line_*` /
`paper_guard` keys). Nothing in vision / control / configs changed. Plan step 1 (car-camera clip) skipped
by the user's instruction: every "car camera" number below is a synthetic stand-in, marked as such.

## Files

| file | what |
|---|---|
| `measure_photos.py` -> `photo_numbers.txt` | board / floor / label HSV per region, glare profile |
| `measure_flutes.py` -> `flute_numbers.txt` | flute pitch / amplitude at full resolution |
| `hue_sep.py` -> `hue_sep.txt` | board vs floor separation by hue (real photo pixels) |
| `pink_plastic.py` | synthetic pink corrugated-plastic board in the car camera (texture generator) |
| `eval_pink.py` -> `eval_all.csv` (`eval_quick.csv`) | 217 scenes x the 7 distinct detector configs of the S15d profiles |
| `summ.py` -> `summary.txt` | failures per config, colour grid, false-ink shares |
| `eval_offboard.py` -> `eval_offboard.txt` | Q4 paper_guard off the board onto the grey tile floor + board check (Q6) |
| `frames/contact_sheet.jpg` | synthetic scenes (the photo crops `label_crop.png` / `flute_crop_x4.png` / `pink_*_small.jpg` stay local, like the photos) |

Run from the repo root with `PYTHONPATH=.` (e.g. `PYTHONPATH=. .venv/Scripts/python.exe races/s14y3/eval_pink.py`;
full grid ~15 min on 8 processes, `--quick` ~4 min).

## What the photos measure (phone camera)

- **Board:** H 176-177 (cool, top-down) / 0-1 (warm desk light); S 79-85 / 110; V 187-200. Uniform: row-mean
  V 183-197 (max / min 1.08), column 1.05. The "glare band" is a 5-8 % brightening, S unchanged (79).
- **Flutes:** invisible top-down. High-pass V std 0.1-0.2 along / across (p2-p98 0.5-0.8 V) vs a pixel
  noise of 2.3-2.5 V; no stable period (8 px = JPEG blocks). Trough depth < 0.01 of V.
- **Label:** white (V 198-215, S ~30 incl. the print), ~4.1 x 8.4 % of the board's sides, **a barcode with
  ~0.5-1 mm black bars running along the board's long side**, text "AR541-7 PINK". Thin light cut edge.
- **Floor (the room in the photos):** grey tile, H 16-20, S 61-79, V 135-163 = **0.69-0.84 x the board's
  V**; grout V 0.86 x tile.
- **Scale to the car:** camera 3.2 cm high, lane 5 cm (centre line to edge). A 3-5 mm flute pitch =
  0.06-0.10 lane widths = ~36 px apart at the nearest scan row; the label (~4.3 x 5 cm if the board is
  1 m long) is ~1 lane width square. What the phone cannot see, the car's camera sees large.

## Synthetic texture (`pink_plastic.py`)

`paper_frame` geometry (the S14y2 tests' lane), drawn at 3x and area-averaged, noise 2.4 V:
board colour (H / S / V grid), flutes as a V ripple in ground coordinates (depth `a` = trough drop, pitch
0.06 / 0.08 / 0.10 lane widths, angle 0 = along the heading, converging on the vanishing point like lane
lines / 30 / 90 deg; plus "ridge" = thin specular lines), glare (band across at depth Z / lamp streak along
the view at lateral X, blend to white g 0.4-0.95), the label + barcode (5 positions, bars along / across),
board edge (far / side) on the measured grey tiles with grout and a dark shadow line, sheet seams (dark gap
0.03 lane widths). Start-up = 6 frames on the plain board (polarity vote + guard reference), then 3 frames.

## Answers

### Q1. Pink S / H through the car camera: **not measured (no clip)**; the working range instead

Synthetic grid (board H 170 / 176 / 1 / 6 / 10 / 14 x S 30 / 55 / 80 / 110 / 140, V 235; V 150 / 190 too):

| ink | race_default (= s14y2 / s14g / s14g3 here) loses it on |
|---|---|
| black (V 25) | **never** (every H / S / V, tier 0, error 0.04 lane widths) |
| blue S 150 | board S 140 (any H); H 14 at S >= 80 |
| blue S 122 | board S >= 110 (any H); H 14 at S >= 55 |

- The hue rule needs blue S >= board S + 30 (`line_hue_sat`) **and** the board hue inside
  `line_hue_paper_h` (150 .. 12). H 14 is outside: then only `line_sat_delta` (+90) is left.
- The photos put the board at H 176-1, S 80-110: inside the gate with 11-15 of margin; S 110 (warm
  light) already loses blue S 122. A car-camera AWB that pulls the board to H >= 13 (salmon) or S >= 140
  loses moderate blue. **Black ink is safe across the whole grid.**
- To settle Q1: 10 s of car video on the blank board under the race-room light ->
  `races/s14y2/measure_hue.py` (band paper H / S) -> read this table.

### Q2. Flutes / glare as false lines: **no** (numbers)

- Flutes: no false ink (0.0 % of the band pixels on the blank board) and tier 0 / error 0.04 with lines,
  for every config, at depth a = 0.01-0.25 (pitch 0.06-0.10, along / 30 deg / across) and ridges 0.3 / 0.6.
  The photo's flute depth is < 0.01: **margin > 25x**. Only at a = 0.45 (trough V = 0.55 x board =
  `line_v_rel` itself, 45x the photo) do s14g5 / s14g6 / s14g8 lose (30 deg: error 0.65; pitch 0.10 at 30 / 90 deg:
  no lock for s14g8); race_default still passes.
- Glare: band across (Z 0.6 / 2) or lamp streak along the view (X -0.4 / 0.3 / 0.8), blend 0.4-0.95:
  **0 losses** with black ink, no false ink. With blue S 122 under a 0.95 streak / band: race_default tier 0;
  s14o2 a false lock 6.2 lane widths off (band), s14x nothing.
- So: straight flutes along the heading are the right *shape* for a false line, but they are ~50x too
  faint to pass `line_v_rel` 0.55. A car clip must still confirm the grazing-angle flute depth (< 0.25).

### Q3. Ink on plastic: **unknown which (ask the lecturer)**; what is accepted

- Black / dark ink: tier 0 while ink V <= ~0.51 x board V (V 120 on V 235: pass; V 140 = 0.6: **no lock,
  all configs**: `line_v_rel` 0.55). Glossy marker that reads lighter than ~0.55 x the board (sheen
  towards the lamp) drops out.
- Width: 0.3x / 0.5x / 1x of the 3 mm reference (~1 / 1.5 / 3 mm): all tier 0, error <= 0.04.
- Coloured: see Q1 (blue S >= board S + 30, board hue inside the gate). Red on pink: no fix (S14y2).
- Board check contrast: black V 25 -> 9.0, V 60 -> 3.9, V 90 -> 2.6, V 120 -> 1.95 (warning only < 1.4).

### Q4. Label, board edges, sheet seams: **one real gap: the floor past the board is not rejected**

- **Label + barcode:** 1.1-7.0 % of the band pixels taken as ink (the bars are black). With the lane in
  view: tier 0, error <= 0.07 (label inside the lane) in every config. On a blank board a barcode with bars
  along the heading gives a lane (a single straight dark line does): only relevant if the car sees the
  label with no track line in view (the label sits in a corner).
- **Board edge on the floor, lines in view:** far edge Z 2 / 4 / 7 and side edges: tier 0, error 0.04,
  every config, cool / warm / light-grey floor.
- **Car facing OFF the board (`_off_board`: board strip + floor + dark marks), share of frames with no
  lane (1.00 = rejected):**

  | board | grey tile cool 0.71x | grey tile warm 0.82x | light grey 0.85x | wood (ref) |
  |---|---|---|---|---|
  | white | 1.00 all | **0.00 all** | **0.00 all** | 1.00 |
  | pink S80 / S110 / S40 / salmon H8 / H14 | **0.00** (s14g8 1.00 at edge 0.8 only) | **0.00 all** | **0.00 all** | 1.00 |

  `paper_guard` rejects a floor by brightness (< 0.7 x the band level) or by warmth, but `guard_warm_dark`
  (race_default) waives a warm-only failure; the tile is 0.69-0.84 x the board, so it passes as paper. The
  cool tile sits on the threshold: V 167 is 0.696 x white paper (240, rejected) but 0.711 x the pink (235, kept). **Not pink-specific, but the
  lecturer's room has this floor.** The S14g board-edge rules (s14g8) catch one geometry only.
- **What separates them (real photo pixels, `hue_sep.txt`):** paper = hue within +-8..12 of the board's
  learnt hue keeps **100 %** of the board pixels and takes **0 %** of the floor, in both photos / both
  lights (+-15 takes 39 % of the warm floor). Pink is not in `guard_warm` (5-55); salmon H 5-12 is, and the
  floor is H 16-20: the margin under a warm lamp is small, hence a learnt hue +- ~10, not a fixed range.
- **Sheet seam:** across the lane or along it beside the lines: no effect. **Along and exactly under the
  dashed centre line: every config locks one lane off (tier 0 lost, error 3.1 lane widths)**: the seam joins
  the dashes into a solid line. Only if the race board is several sheets: ask / check on race day.

### Q5. Grip on plastic vs paper: **not answerable offline**

- The sim is kinematic (no slip model; `car_real_board.yaml` has no grip key), so a `car_real_board`-style
  variant can only express slip as a larger turning radius / lower yaw gain.
- What would change: rubber on polypropylene is usually less grippy than on paper, and the flutes are a
  ridged surface; the board is rigid and flat (no S9d paper bends).
- Measure on the car (S14y6): full-lock circles at 16 % on the plastic vs the S14q numbers (left 53-61 deg/s,
  R 0.146 m; right ~0.125 m): if R grows > 10 %, add a `car_real_pink.yaml` sim variant (new card).

### Q6. Does race_default still choose correctly in the S15d picker: **yes**

- **Performance:** over the 217 scenes, failing scenes per config: race_default / s14g / s14h* 25,
  s14g3 25, s14y2 25, s14g5 / s14g6 26, s14g8 28, s14o2 48, s14x 66. Every race_default failure also fails
  in every other config (blue on S >= 110 or H 14, ink V 140, seam under the centre line): **no profile beats
  race_default on any scene**; s14o2 / s14x lose moderate blue on pink (S14y2); s14g5-g8 lose only at flute
  depth 45x the photo.
- **Board check** (static texture, 0.7 V temporal noise = motion 0.79, `eval_offboard.txt`): **217 / 217
  scenes -> `race_default`**. Paper read pink on every board H 170-10 (all S 30-140, flutes, label, edges,
  seams, glare but one). H 14 reads "warm" (S >= 55; the "floor in view" warning) or "white" (S 30); a 0.95
  glare band at the near rows reads "white" with the pink as "red" ink. Ink "black" right on every dark-ink
  scene (V 25-120); **"ink none" on 33 scenes** (blue on board S >= 80 / 110, where the +60 S step fails though
  the detector sees it; ink V 140): the profile then comes from the fallback, with a misleading warning.
  The choice is right; the read-out needs S14y5.

## Go / no-go list (each behind a key, off by default; S15d rule)

| # | change | go? | why |
|---|---|---|---|
| 1 | `paper_guard` paper-hue test on a coloured board: learn the board hue at start-up (when the bands read pink, S >= 30), paper = hue within +-10 of it; the floor fails even when as bright | **GO** (S14y4) | Q4: grey tile 0.71-0.85x is never rejected (0.00 in every config); hue separates 100 / 0 % in the photos |
| 2 | `line_hue_paper_h` from the learnt board hue (+-15) instead of the fixed 150..12 | **GO, same card** (S14y4) | Q1: H 14 loses blue; a fixed wider gate would take warm-lit white paper (H 15-30, S14y2) |
| 3 | board check: coloured ink with the hue rule; paper S median robust to near glare | **GO** (S14y5, laptop) | blue S 150 on pink S 110 reads "ink none" while the detector sees it; near glare reads the board "white" |
| 4 | flute / glare filtering | **NO-GO** | 0 losses at > 25x the photo's flute depth, glare to 0.95 |
| 5 | label / barcode mask | **NO-GO** | no centre error with the lane in view (<= 0.07) |
| 6 | seam handling in the dash chain | **NO-GO for now** | only a seam exactly under the centre line; check the board on race day |
| 7 | `line_v_rel` above 0.55 for glossy ink | **wait** | depends on the lecturer's ink (Q3); the clip decides |
| 8 | sim pink texture / grip variant | **wait** | sim is kinematic; the texture already runs offline; grip needs S14y6 numbers |
