# Real-car findings (S13a)

Hands-on findings for the physical car ("FPV CAR HD720", manual NO.6401/6405/6406), measured on 2026-12-02 and 2026-12-03 from the Windows laptop. S13 builds `RealCar` and `car.yaml` from this note. Status per item: **measured**, **inferred** (from one capture, still to confirm on the car), or **open**.

## 1. Link

| Item | Value | Status |
|---|---|---|
| USB-C port | Charging only. Windows sees no new device (no UVC camera, no COM port, no RNDIS adapter). | measured |
| WiFi access point | SSID `WL_FPV_CAR_<8 digits>` (ours: `WL_FPV_CAR_64933830`), open (no password), 2.4 GHz channel 1, 802.11n, link rate 57.8 Mbit/s | measured |
| Addresses | Car `172.16.11.1`, laptop gets `172.16.11.2` by DHCP; no internet on this AP. Car MAC changed between power cycles (`02:00:11:22:78:c9` → `02:00:11:22:0e:e8`, locally administered): identify the car by SSID + IP, never by MAC | measured |
| Clients | One at a time (manual). One laptop join failed while the phone had been on the car AP. | inferred |
| Ping laptop → car | 25/25 replies, 0–14 ms | measured |
| Open TCP ports | 23 (Telnet, not used), 554 (RTSP, `Server: rtsp_demo`) | measured |
| RTSP | Answers OPTIONS, but DESCRIBE on 18 common paths returns `454 Session Not Found`, also while the UDP stream runs. Not the video path. | measured |

Laptop WiFi (Intel AX201, read 2026-12-02): power plan "Battery Optimizer" sets wireless power saving to **Maximum Performance on AC, Medium Power Saving on battery**; MIMO power save "Auto SMPS"; roaming aggressiveness "Medium"; transmit power highest. All measurements in this note were taken on AC power. Race-day setting (chosen): **laptop plugged in** (or the DC wireless setting raised to Maximum Performance); roaming aggressiveness "Lowest" is worth trying, because a background scan can stall a 2.4 GHz link for 100+ ms (not measured yet).

Consequence: the laptop has no internet while it drives the car. The race-day laptop needs a second uplink (phone USB tethering) if anything online is required; the drive loop itself is local.

## 2. Session / video start (UDP 23459)

Captured from the official Android app with PCAPdroid, then replayed from the laptop. Laptop binds local UDP 23459 and sends to `172.16.11.1:23459`:

| Packet (hex) | Meaning | Car reply |
|---|---|---|
| `a88a 2100 0600 0000 0100 0000 0000` | opened at app start and at app exit (purpose open) | `a88a 2100 0200 0000 0100` |
| `a88a 2000 0800 0000 0100 0200 0000 d204` | start video to the sender's UDP port `0x04d2` = **1234** | `a88a 2000 0200 0000 0100` |

Layout (inferred): magic `a8 8a`, command (u16 LE), payload length (u32 LE), payload. The app repeats the `0x20` packet; the laptop re-sent it every 1 s and the stream never stopped (12 s run).

## 3. Video stream (UDP 1234, car → laptop)

| Item | Value | Status |
|---|---|---|
| Codec | **H.264** Annex-B (NAL 7 SPS, 8 PPS, 6 SEI, 5 IDR, 1 P-slice). The manual's "H.265" is wrong for the live stream. | measured |
| Resolution | 1280×720 | measured |
| Frame rate | **25.0 fps** (frame timestamps: dt p50 33.4 ms, min 33.2, max 66.6 ms) | measured, 12 s |
| GOP | IDR + SPS/PPS every 25 frames (1 s) | measured |
| Bit rate | ~2.3 Mbit/s, ~210 UDP packets/s, frame size p50 9.1 kB, max 66.8 kB (IDR) | measured |
| Loss | 300/300 frames complete, 0 missing frame indices, 298 decoded with OpenCV 5.1 FFmpeg | measured, 12 s, laptop 1 m from the car |

Each UDP packet = 32-byte header + one fragment of one encoded frame (all fields little-endian):

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | magic `c6 6c a5 5a` |
| 4 | 4 | total frame length (bytes) |
| 8 | 4 | frame index (0, 1, 2, ...) |
| 12 | 4 | timestamp, µs |
| 16 | 2 | 0 |
| 18 | 2 | 0 or 1 (purpose open) |
| 20 | 2 | number of fragments in this frame |
| 22 | 2 | fragment index |
| 24 | 4 | fragment offset in the frame |
| 28 | 4 | fragment length (1440 for all but the last) |
| 32 | n | fragment payload |

Decode cost (measured offline on the captured 12 s, OpenCV 5.1 FFmpeg, CPU, 8 cores, 3 runs): **1.0 ms p50, 1.7–2.0 ms p95, 9–14 ms max** per 720p frame (max = IDR), the same with `threads;1` and with slice threads; resize to 640×360 adds 0.2 ms. CPU decode is not a bottleneck, so no GPU decode is needed.

Decoder hold-back (measured with PyAV 19.0.2 / libavcodec 63.1, one car frame fed per call, 298 frames):

| Decoder setting | Frames held back | Added delay at 25 fps | Decode ms p50 / p95 |
|---|---|---|---|
| default, `thread_count=1`, `SLICE`, `flags=low_delay` | **0** | **0 ms** | 1.7–2.2 / 3.7–4.7 |
| `FRAME` threads, 4 | 3 | 120 ms | 0.4 / 2.9 |
| `AUTO` threads (8 cores) | 8 | **320 ms** | 0.3 / 2.2 |

The stream has no B-frames, so a single-threaded decoder returns each frame on the call that receives it. Frame threading only looks faster per call because it hands back an older frame. **Chosen decode path for S13:** PyAV `CodecContext("h264")` fed one reassembled frame per call, `thread_type` SLICE or `thread_count=1` (never FRAME/AUTO); OpenCV `VideoCapture` is not used for the live stream (no control over its threading, and the stream is raw UDP, not RTSP).

### Camera latency (glass → decoded frame)

Method: the laptop screen flips full-screen black ↔ white 30 times at random 0.6–1.0 s intervals; the car camera faces the screen from ~30 cm (car on its charger, stationary). Every complete frame is decoded live with the S13 path (PyAV h264, `thread_count=1`, one frame per call, frames dropped until the first SPS/IDR). Latency = time the decoded frame shows the brightness step (≥ 30 % of the black-white range vs. the frame before the flip) − flip time. Includes the laptop display's own refresh (≤ 16 ms at 60 Hz), so the camera alone is slightly faster.

| Segment (measured, 30/30 flips, 2026-12-02) | p50 | p95 | min–max |
|---|---|---|---|
| **flip → decoded frame ready** | **157 ms** | **180 ms** | 126–189 ms |
| flip → frame fully received (camera + encoder + WiFi + reassembly) | 151 ms | 175 ms | 117–181 ms |
| decode per frame, live, single thread | 4.9 ms | 15 ms | max 41 ms |

Decoder hold-back during the run: 0 frames. Almost all of the delay is in the car (camera exposure + encoder + WiFi), not on the laptop. The simulator's injected latency (R-2, 100–300 ms) brackets the measured value.

Risk found: one live run with `thread_type=SLICE` crashed the Python process inside `CodecContext.decode` (Windows access violation, no Python exception). Not reproduced offline on the 12 s capture, with or without the SPS guard. The clean 30/30 run used `thread_count=1` + the SPS guard + logging every frame before decode (`*_aus.bin`). S13 should keep both, and run decode so that a native crash cannot take the kill switch down with it (e.g. a watchdog on the capture thread / process).

**Crash reproduced (2026-12-03, measured offline on the 205 s floor recording, 5147 frames, PyAV 19.0.2, `thread_count=1`, SPS guard):** `CodecContext.decode` crashes the process (access violation) at a random frame (seen at 469, 2778, 3004, ...) in **every** run where the decoded frames are read: plane buffer via `np.frombuffer`, `to_ndarray()`, `to_ndarray(format="gray")`, `bytes(plane)` copy, packets kept alive, `ctx.parse()` packets (9/9 runs crashed). The same loop that decodes but never reads a frame finished 4/4 runs. OpenCV 5.1's FFmpeg decoded the same stream (written out as raw `.h264`) 2/2 runs, all 5147 frames. So the fault is in this PyAV build's decode path, not in the stream. **S13 decision:** do not run PyAV 19.0.2 in the drive process. Either decode in a separate capture process (a crash restarts it; the control and kill path never shares its memory), or use another decoder (OpenCV FFmpeg on a pipe or another PyAV version) after a 5-minute soak on the recordings in `data/raw/s13a/`. Pin whichever version passes the soak.

### Live arrival at the laptop

Live arrival at the laptop (measured, 3 runs, 12–40 s each): 25.0 fps, frame gap p50 33.3–33.7 ms, p95 ~70 ms (one 25 fps frame late), max 345 ms in a clean run.

**Clean 60 s run (2026-12-03, `car_floor.py` phase 1):** car still on the floor, laptop on AC power ~1–3 m away, neutral control at 20 Hz, no beeps or decoding in the loop.

| Item | Value |
|---|---|
| Frames | 1500 / 1500 in 59.95 s = **25.00 fps**, 0 missing frame indices, 0 incomplete frames |
| Arrival gap | p50 **33.6 ms**, p95 **68.8 ms**, p99 72.0 ms, **max 107.4 ms** |
| Gaps over 100 / 200 / 500 ms | 1 / 0 / 0 |
| Car timestamp gap | p50 33.3, p95 66.6, max 66.6 ms |

The ~67 ms gaps are already in the car's own timestamps: the encoder emits a 30 fps sensor at 25 fps by skipping every 6th sensor frame. So the WiFi added at most ~41 ms over the camera's own timing in 60 s. Over the whole 205 s session, with the car driving circles 1–3 m away, the max gap was 113.4 ms (3 gaps over 100 ms, 0 over 200 ms). **Against the 500 ms frame watchdog (REQ-05): at least 4.4× margin.** The 345 ms gap of the earlier run was most likely the probe itself: `car_failsafe.py` calls `winsound.Beep` (blocks ~0.3 s) inside its receive loop. That is a laptop-side stall, so a capture thread must never share a loop with anything that blocks.

A frame is complete when its fragment lengths add up to the total frame length. The decoder must start at an IDR (the first 1–2 P frames before it are dropped).

### Stream metadata and the 1 Hz frame jump (2026-12-03)

Method: offline parse of `car_floor1_aus.bin` (5148 frames, 206 s; the first 55 s with the car still): NAL types, SPS / PPS and the first slice header of every frame (bitstream parse, slice QP = `pic_init_qp` + `slice_qp_delta`), frame sizes, laptop arrival gaps; the still segment decoded (PyAV 16.1.0, `thread_count=1`) for the mean absolute difference of consecutive frames (gray, every 8th pixel). The 30 screen flips of `car_latency4_raw.json` classified by frame type.

| Item | Value | Status |
|---|---|---|
| Profile / level | **Baseline** (66), level 3.1, CAVLC, 1 reference frame, 1 slice per frame, no B-frames: no reorder delay in the decoder | measured |
| GOP | IDR every 25 frames, always at **`frame_idx % 25 == 1`** (206 / 206) | measured |
| Bit rate | 2.08 Mbit/s over 206 s (I-frames 15 % of the bytes) | measured |
| Frame size | I 40.5 kB p50 / 59.4 p95 / 65.5 max; P 8.8 kB p50 / 13.3 p95 / 26.9 max | measured |
| Slice QP | I 27–28 (26–32), P 29–30 (up to 36); flat across the GOP (still scene: 29 at every P position) | measured |
| Arrival gap ending at an IDR | 42.7 ms p50 vs. 33.6 ms for P frames; the frame after the IDR follows 22 ms later. **An IDR arrives ~9 ms late** (airtime of ~46 fragments) | measured |
| Largest 5 % of arrival gaps | 0.4 % end at an IDR (base rate 4 %): the tail is the 30 → 25 fps skip (67 ms gaps), not the IDR | measured |
| 1 Hz frame jump | every IDR is a frame-difference spike on a still scene (**54 / 54**; IDR median 1.70 vs. P 0.084, ~20×): P frames of a static scene mostly repeat the reference, the IDR redraws the whole texture (keyframe pumping). 187 other P frames also exceed 3× the median: not explained yet | measured |
| Latency flips on an IDR | 0 / 30 (first changed frame phase in the GOP 0–24, never 1); flip → arrival spread 117–181 ms ≈ frame-phase sampling (sensor 30 fps + skip), not network | measured |
| Encoder controls | only `0x21` (open) and `0x20` (start stream) known; the `0x20` payload field `0200` is unexplained (stream select? to probe in S13b); Telnet unexplored | open |

Latency split estimate from these numbers (S13c-a measures it per frame): ~100–110 ms fixed on the car (fastest flip → arrival 117 ms minus display lag), 0–67 ms waiting for the next sensor frame (most of the p50 → p95 spread), WiFi 2–3 ms per P frame (+9 ms on an IDR), laptop arrival → loop 8.2 / 21.2 ms (decode, BGR, shared memory, poll; p95 = IDR decode), perception ~10.5 / 13 ms, packet → wheel 14 / 22 ms. About 85–90 % of the glass → loop delay is on the car.

## 4. Control (UDP 23458, laptop → car)

16-byte packet, sent by the app every **51 ms (~20 Hz)** even when the sticks are centred; the car does not reply:

```
ca 47 d5 00 00 00 00 00 | 66 | CH1 | CH2 | CH3 | B12 | B13 | XOR | 99
```

| Byte | Value |
|---|---|
| 0–7 | header `ca 47 d5 00 00 00 00 00` (constant in the capture) |
| 8 | start `0x66` |
| 9, 10 | CH1, CH2: stick channels, neutral `0x80` |
| 11 | CH3 `0x80` (constant in the capture) |
| 12, 13 | `0x00` (constant; flags such as trim / gyro / rate are expected here, open) |
| 14 | checksum = XOR of bytes 9–13 (verified on all 244 captured packets) |
| 15 | end `0x99` |

Neutral packet: `ca47d500000000006680808000008099`.

Channel mapping (measured: laptop sent each channel at ±20 for 2 s, wheels off the ground, matches the app capture where the throttle moved first):

| Channel | Function | Sign |
|---|---|---|
| CH1 (byte 9) | steering | `> 0x80` right, `< 0x80` left |
| CH2 (byte 10) | throttle | `> 0x80` forward, `< 0x80` reverse |

±20 (≈ 16 % of full scale) already moves both: no large deadzone at that step (exact deadzone open, S13 sysid).

Failsafe (measured once): throttle +20 for 2 s, then the laptop stopped sending control packets for 8 s → the wheels **stopped on their own before control resumed** (observer: "in the middle" of the silence). A lost link is not a runaway.

**Failsafe timeout ≈ 0.9 s, motor cut together with the LED.** Two phone runs of `car_cmdlat.py` (§5): after 2 s of throttle +20 the laptop stops sending. LED off 0.84–0.90 s (run 1, 30 fps) and 0.90 s (run 2, 240 fps) after the red screen. In run 2 the rear wheel keeps full spin until the LED goes off, slows from ~15 ms later (the same delay as a throttle command, below) and is still ~55 ms after that (light tape friction on the tyre helps). The last packet left 0–50 ms before the red screen was drawn, plus the display lag, so the control timeout is ≈ 0.9–1.0 s after the last packet (likely a 1 s firmware timer). The LED stays off for the rest of the 8 s silence and is back on in the first frame after control resumes. For S13: a dropped link stops the car after ≈ 1 s; at race speed that is the worst-case runaway distance, so the kill switch must send neutral actively, not just stop sending.

### Command latency (screen → wheel motion)

Method (run 2, 2026-12-02): phone Slow motion (240 fps, ~4.2 ms per frame, on a stand), car on a stand with the wheels up, white tape on the rear tyre. `car_cmdlat.py` keeps the screen mid-gray and flashes a corner patch white in the same loop pass that sends the first packet of a step (6 × steer +38, 6 × throttle +20, 1.5 s each). Motion start = first frame where the wheel's rim pattern departs from a reference taken at +6…+14 ms (after the screen has settled), minus the same score on the static car body (exposure control), above 0.010 for 3 frames (`cmdlat_video.py`). The throttle steps leave the front wheel at the body level, so the score is motion, not light.

| Segment (measured, 2026-12-02) | p50 | p95 | min–max |
|---|---|---|---|
| screen patch → steering wheel starts turning (6) | **22.5 ms** | **28.9 ms** | 18–30 ms |
| screen patch → rear wheel starts spinning (6) | **13.7 ms** | **14.8 ms** | 12–15 ms |

The screen lags the packet by the display delay (DWM + panel, not measured), so packet → motion = these numbers + the display lag. The throttle values sit at the lower edge the reference window allows (motion could start slightly earlier, not later). The camera latency (§3) was measured from the same kind of screen flip and includes the same display lag with the opposite sign, so it cancels in the sum: **glass → wheel motion ≈ 157 + 14 ≈ 170 ms (throttle) and 157 + 22 ≈ 180 ms (steer) at p50; ≈ 210 ms at p95 (180 + 29, upper bound)**, plus the laptop's own processing per frame and any wait for the next send slot. S13 should send a control packet as soon as a command is computed (not on a fixed 20 Hz tick, which adds up to 50 ms) and keep a ≥ 20 Hz keepalive.

Car LED (observed): **blinking white** = no controller (also while the laptop streams video without sending control packets); **purple** = control packets arriving on UDP 23458 (laptop or app). It is a visible "control link alive" check for race-day setup and for timing the failsafe.

Video does not need control packets: frames kept arriving at 25 fps while no control was sent (150 frames in 6 s); only the 1 Hz `0x20` packet on UDP 23459 was sent.
In the capture (app rate setting 30 %) CH1 spans `0x5a`–`0xa6` and CH2 `0x5f`–`0xa5`, i.e. **±38 around 0x80 = 30 % of 128**: the rate limit is applied by the app inside the packet, so the laptop can command the full range: steering beyond ±38 turns further (measured, next subsection); the exact saturation points are open.

### Car on the floor: gyro, 100 % range, deadzone, braking (2026-12-03)

Method: `car_floor.py` (one session, car on a smooth tiled floor in a ~3 × 3 m clear area; each stage starts after 2.5 s at neutral with a spoken + on-screen announcement), recorded with the car's own camera. `car_floor_an.py` measures yaw from the camera. The horizontal shift of the upper image half between frames (phase correlation, 160 × 90 gray) gives a yaw-rate proxy in px/s. For the segments that circle cleanly, the lap period from frame self-similarity gives yaw = 360° / period with no focal length needed. Four such segments gave 0.90–0.98 °/px (median **0.92 °/px at 160 px width**), which converts the other segments' px/s to °/s. Steady values below skip the first 2 s of each 8 s step. A handheld phone video (1080p, 30 fps, `races/20261203_092458.mp4`, gitignored) was aligned to the probe log through the stage label window, which is readable on the laptop screen in the video: video time = log time − 16.9 s, ±0.5 s. It is used only for what the car camera cannot show: where the car is, and how big its path is.

| Steer | Throttle | Yaw rate (steady) | Note |
|---|---|---|---|
| +38 (right) | +22 | **11 °/s** | barely rolling |
| +38 | +30 | **63 °/s** | |
| +38 | +38 | **125 °/s** | period 2.87 s |
| +64 | +30 | **137 °/s** | period 2.63 s |
| +127 | +30 | **0 after ~1 s** | **wheel stuck in a tile grout joint** (phone video: still on the joint at +0.7…+2.2 s, freed by hand at ~+3.7 s), then ~10 °/s; a floor effect, not a car fault; clean full right lock not measured |
| −38 (left) | +30 | **84 °/s** (period method 90) | |
| −127 | +30 | **146 °/s** | period 2.47 s |
| +127 | +64 (4 s) | 30–125 °/s, median ~59 | erratic: wheel scrub / skids at full lock |
| +127 | +127 (3 s) | 66–121 °/s, median ~90 | erratic, as above |

- **Gyro / steering mode (measured: yaw rate from the car camera, path size from the phone video):** at fixed steer +38 the yaw rate rises ~11 → 63 → 125 °/s for throttle +22 → +30 → +38. That is roughly ∝ (throttle − ~20), with no plateau. A yaw-rate (gyro) mode would hold the yaw rate near a set value once the car rolls. The car instead behaves like the wheel-angle (bicycle) model the simulator uses, so S14 needs no `steer_mode` for the race speed range. The phone video confirms it: at +30 and +38 the car draws a circle of about the same size against the floor tiles (handheld camera, so roughly ±25 %), while the yaw rate doubles (lap 5.7 → 2.87 s). The same radius at twice the yaw rate means twice the speed, which is wheel-angle steering. At +22 the car only crawls on the spot, so it is not a speed point. A gyro may still act as a stabiliser on top, but it does not set the turn rate. Whether a gyro can be switched off is still open: the app's gyro toggle was never captured, and bytes 12/13 stayed 0.
- **100 % steering range (measured):** values beyond ±38 steer further. At throttle +30, steer +64 gives 2.2× the yaw rate of +38, and −127 gives 1.7× that of −38. The packet range is not capped at the app's 30 %. Where the lock saturates (between 64 and 127) is open, because the +127 right step stuck in a tile joint (−127 left gave 146 °/s vs. 137 at +64 right, so the lock may already saturate near ±64).
- **Left/right asymmetry (measured):** at ±38 and throttle +30, left gives 84 °/s and right 63 °/s. Steering centre / trim is off or the linkage is asymmetric, so S13 sysid fits the steer offset and gain per side.
- **Throttle deadzone (measured, floor, steer +38, ramp 1 step per 0.25 s):** creep from about ±6 to ±9 (1–3 px/s), sustained motion from **+14 forward / −15 reverse**, real rolling from ~±20. So about **±14 of 127 (≈ 11 %)** does nothing, and +22 is still only a crawl at full lock. Forward and reverse are symmetric. Values beyond +38: the ramp was still speeding up linearly at +40, and +64 / +127 ran at full lock, where the tyres scrub, so the yaw numbers do not show their speed. The phone video does show the car covering clearly more floor per second at +64 and +127, on a wide skidding path instead of a circle. **Values beyond +38 are faster** (visual); speed vs. throttle is for S13 straight-line sysid.
- **Braking / reverse on CH2 < 0x80 (measured):** no ESC brake-then-reverse lockout. Throttle −30 while rolling forward at +30 reverses at once: the yaw sign flips within the first 0.25 s bin (−88 → +29 px/s) and reaches a steady reverse in ~0.75 s. A second −30 after 1 s at neutral behaves the same. **Neutral stops the car within 0.25 s** (48 → 0 px/s in one bin), a strong drag brake with almost no coast. The phone video agrees: on the reverse command a **red rear light** comes on and the car backs up at once; at neutral it stands still on the same spot of the tile grid. For S13: a kill = active neutral already stops the car in under 0.25 s, so reverse is never needed to brake, and must not be sent as a "brake", because it drives backward.

## 5. Tools and raw data

Scripts in `app/tools/car_probe/` (investigation only, not the S13 `RealCar`). `car_hop.ps1` joins the car AP, runs one probe and always returns to the home WiFi (the laptop has no internet while on the car AP): `car_failsafe.py` (channel / failsafe), `car_latency.py` (screen-flip camera latency, PyAV single-thread), `car_cmdlat.py` (command latency + failsafe timeout, filmed by a phone in slow motion), offline `cmdlat_video.py` (slow-motion video → command latency + motor cut), `car_floor.py` (one floor session: clean 60 s jitter run, then deadzone ramps, circles at 3 speeds, ±38 / ±64 / ±127 steer, throttle bursts, brake test; spoken + on-screen stage names; logs every frame) and offline `car_floor_an.py` (yaw rate from the car camera, `python app/tools/car_probe/car_floor_an.py data/raw/s13a/car_floor1.json`), `pcap_dump.py`, `vid_parse.py`, `buffering_test.py`, `decode_bench.py`. Raw captures (app pcap, video, frames that show the room) stay local in `data/raw/s13a/` (gitignored).

Next measurement (planned): phone slow motion (240 fps, ~4 ms per frame) filming the laptop screen, the wheels and the LED while `car_cmdlat.py` runs: screen WHITE = command sent (6 × steer right +38, 6 × throttle +20), RED = control packets stopped. Gives command latency (screen → wheel motion, p50/p95; biased low by the display lag, ~1 screen frame) and the failsafe timeout (red → LED leaves purple, red → wheels stop). Use the phone's per-frame timestamps, not a nominal fps; copy the original file (not via WhatsApp).

Run 1 (2026-12-02, `cmdlat1.mp4`): the phone recorded **normal video at 30 fps** (3519 frames, 33.4 ms median step), handheld, with the car held in the hand in front of the screen. Screen steps line up with the probe log to one frame (video time = log time + 47.50 s for all 28 steps). The failsafe timeout came out of it (§4). **Command latency did not:** the front wheels are ~40 px in the frame, so steering is not visible; on the rear wheel a frame-to-frame rim-pattern score separates spinning (0.4–0.7) from still (~0.1), but each full-screen black → white flip changes the phone's exposure, the moving camera breaks the wheel tracking, and at 33 ms per frame the start of spin is not resolvable. Rerun (run 2) with: the phone's **Slow motion mode** (not normal video), phone on a stand, car resting on a box with the wheels free (not held), a strip of white tape on one rear tyre, the screen and the wheels close up in the same frame; `car_cmdlat.py` now keeps the screen mid-gray and flashes only a small corner patch, so the exposure does not jump.

Run 2 (2026-12-02, `cmdlat2.mp4`): phone Slow motion, `com.android.capture.fps = 240`, stored at 29.9 fps (20 037 frames, 670 s playback = 83.5 s real). The phone's per-frame step is constant in the file, so real time = pts × stored fps / 240, then fitted to the probe log (scale 1.003 from STEER 1 to RED). Command latency and the motor cut are in §4. Analysis: `python app/tools/car_probe/cmdlat_video.py data/raw/s13a/cmdlat2.mp4 data/raw/s13a/car_cmdlat2.json 240 660,860,120,230 875,355 825,190` (patch and wheel crop positions are per video).

## 6. Status (S13a closed 2026-12-03)

- [x] Which channel is throttle and which is steering, and their sign (§4).
- [x] Full range at 100 %: steering beyond ±38 turns further (+64: 2.2×, −127: 1.7× the yaw rate of ±38); throttle beyond +38 is faster (phone video); deadzone ±14; CH2 < 0x80 = immediate reverse, neutral brakes in < 0.25 s (§4, floor). The +127 right stall was a tile grout joint. Open: steer saturation point, speed vs. throttle in numbers.
- [x] Failsafe exists: the car stops when control packets stop; video needs no control keepalive (§4).
- [x] Failsafe timeout in seconds: ≈ 0.9–1.0 s after the last packet; the motor cuts together with the LED (§4).
- [x] Gyro: wheel-angle behaviour, measured: yaw rate ∝ speed at fixed steer, and the phone video shows the same circle size at +30 and +38 (§4 floor). Open: switching a gyro off (app toggle never captured).
- [x] Camera latency p50 / p95 on the S13 decode path: 157 / 180 ms (§3).
- [x] Command latency (screen → visible motion): steer 22.5 / 28.9 ms, throttle 13.7 / 14.8 ms p50 / p95 + display lag; glass → wheel ≈ 170–180 ms p50 (§4).
- [x] Decode ms per frame (CPU, §3); hardware decode not needed.
- [x] Clean 60 s jitter run: 1500/1500 frames, gap p95 68.8 ms, max 107.4 ms, at least 4.4× under the 500 ms frame watchdog (§3).
- [ ] Left for S13 (not S13a): WiFi power saving on vs. off (race laptop runs on AC = Maximum Performance), Telnet (port 23) unexplored, PyAV decode crash (§3; solved in S13, §8).

## 7. Implementation notes for S13 / S14 (from the overnight hardening review, 2026-12-03)

- `RealCar.get_frame()` must not block: it returns the newest decoded frame or `None`. `set_control()` is thread-safe and only stores the command plus a send. Then `_car_lock` never blocks the kill switch or the frame watchdog.
- The 20 Hz keepalive has its own dead man of ~0.3 s: if the last `set_control()` is older than that, it sends neutral. A hung control loop then never keeps the last command alive for the car's ~1 s failsafe. Every `set_control()` also sends a packet at once (§4: a fixed tick adds up to 50 ms).
- Frame timestamps for `DriveSession` come from `time.perf_counter()` at frame completion (or the source runs with `realtime=False`). Pacing on the stream's PTS drifts and adds sleeps.
- Pin `av` (PyAV) in `requirements.txt`, at a version that passes a soak on the S13a recordings. 19.0.2 crashes natively when decoded frames are read (§3), so it is not the pinned version as is. Done in S13: `av==16.1.0` plus a decode worker process (§8).
- Check that the 720p live stream has the same field of view / crop as the 1080p calibration videos behind `app/vision/config/real.yaml` (vanishing point, ROI top, lane-width k), before reusing those values. The floor run gives ~0.92 °/px at 160 px width as a rough effective scale near the image centre (not a calibration).
- S14 re-tunes the controllers at `--latency 0.18` (glass → wheel ≈ 170–180 ms p50, §4). With the 100 ms tuning, pure pursuit collapsed at 180 / 210 ms. PD stays the safe baseline until the re-tune passes.

## 8. S13 results: `RealCar` on the car (2026-12-03)

**Decoder.** Reading every decoded frame and keeping it alive, as a real loop does, crashes PyAV **19.0.2 and 18.1.1** natively in every soak; **16.1.0 passed 6 / 6**, so `requirements.txt` pins `av==16.1.0`. Decoding also runs in a separate worker process (`app/real/capture.py`: shared memory, two slots, seqlock, newest frame only), so a decoder crash cannot take down control or Kill: the frame watchdog stops the car and the worker restarts (tested). Offline soak through `RealCar` (`app/tools/real_soak.py`, a fake car replaying the S13a stream): 75 s, 1859 frames, 0 errors, the laptop adds 7.7 / 21 ms p50 / p95, hold-back <= 1 frame.

**Live latency through `RealCar`** (`app/tools/real_check.py latency`, screen flips, 30 / 30 detected, 701 frames, 0 dropped, 0 decode errors): flip -> frame in the loop **168 / 196 ms** p50 / p95 (max 203), flip -> arrival 157 / 188 ms. Same as S13a (157 / 180 ms on the bare decode path): the worker, shared memory and newest-only hand-off add ~8 ms, no hidden buffering.

**Live Kill** (`real_check.py kill`, wheels up, through the web `DriveSession`): 3 manual drives and a 3 s autonomous race, each stopped by Kill; request -> neutral packet sent **0.15-0.32 ms**, wheels seen to stop each time; 0 session errors, 25.5 fps, 0 dead-man trips.

**sysid shakedown on the home floor** (`app/training/sysid.py`, ~2 min of driving, 2847 frames, 0 dropped; a hair caught in a wheel before the left sweep, the stop mark moved during the run, so these are tool-check numbers, not car values):

| Quantity | Home floor | Note |
|---|---|---|
| Straight drift at +28 | -1.4 deg/s | trim suggestion +1 |
| Stop after neutral | 0.2 s | as S13a |
| Breakaway deadzone | +25 (ramp 2), ramp 1 no onset by +26 | S13a: +14 sustained; +20 in a circle barely moves (19 deg/s) |
| Straight run +28, 1.5 s | ~0.47 m -> 0.31 m/s average | includes spin-up and braking |
| Yaw at steer +48 | 19 / 96 / 153 deg/s at +20 / +28 / +38 | |
| Right sweep at +28 | 32: 75, **64: 125**, 96: 11, 127: 10 deg/s | right beyond 64 **stalls** (S13a +127 stall too) |
| Left sweep at +28 | 32: 63, 64: 110, **96: 125**, 127: 125 deg/s | left saturates at 96 |
| Minimum radius | ~0.14 m each side | far below the 0.8 m tightest bend |

**Run 2** (same floor, wheels cleaned, battery fully charged, `--pause 5`, 4720 frames, 0 errors), with run 1 re-analysed by the fixed onset rule:

| Quantity | Run 1 (hair, used battery) | Run 2 (clean, full battery) |
|---|---|---|
| Breakaway deadzone (frames) | +14 / +11 | **+9 / +8** (operator: rolling from ~+7) |
| Straight run +28, 1.5 s | 0.47 m (0.31 m/s) | 0.56 m (0.37 m/s) |
| Speed at steer +48 | | 0.16 / 0.37 / 0.47 m/s at +20 / +28 / +38 |
| Right 32 / 64 / 96 / 127 (deg/s) | 75 / 125 / **11 / 10 (stall)** | 51 / 152 / 169 / 169 |
| Left 32 / 64 / 96 / 127 (deg/s) | 63 / 110 / 125 / 125 | 80 / 165 / 161 / 159 |
| Saturation right / left | 64 / 96 | 96 / 64 |
| Minimum radius | ~0.14 m | **0.13 m** both sides |
| Max steer angle (wheelbase 0.044 m) | 17.4 deg | **18.7 deg** |
| Drift / stop after neutral | -1.4 deg/s / 0.2 s | -0.3 deg/s / 0.29 s |

**Deadzone detector bug (fixed):** the live onset limit came from the p99 of the still-camera frame differences. The stream has a single-frame spike about once a second (~8x the median, likely keyframes), so the limit sat above a slow crawl: both runs reported +25 / +26 or no onset, while the operator saw the car roll for 3-5 s before it stopped. The limit is now 3x the **median** still difference with 3 consecutive moving frames; the analysis recomputes the onsets from the recorded frames (`deadzone_onsets_frames`). A 2x limit also fired on motor vibration (5-11).

Conclusions:
- Steering saturation is not a risk for the track's bends (R_min 0.13 m vs. 0.8 m).
- **The run-1 right stall and the left/right asymmetry did not repeat:** with clean wheels and a full battery both sides reach ~165 deg/s, saturating between 64 and 96, and the asymmetry flipped sides between runs. So no per-side scale is justified yet; `real_car.yaml` keeps 64 / 64 (both sides already near saturation) and the deadzone baseline 14 (run 1: 11-14; full battery: 8-9) until two agreeing race-mat runs (S13b).
- **Battery charge changes the car by ~20-30 %** (speed at +28: 0.31 -> 0.37 m/s; deadzone 14 -> 9). S13b and every race start on a full battery; S14 randomises speed gain at least +-20 %.
- The stalled steps are flagged by the analysis and get no radius.

**Ruler (2026-12-03, verified by the operator):** wheelbase **0.044 m**, track **0.026 m front / 0.028 m rear**, camera height **0.032 m**, camera ahead of the rear axle **0.036 m**. For S14's `car.yaml`. Camera pitch not measured yet (S13b, from a live frame of the mat).

## 9. S13c-a: stream instrumentation and latest-frame audit (2026-12-03, laptop only)

**Per-frame stage timing.** Every published frame now carries the car timestamp, arrival `t_rx`, decode done, published, read start / end, the IDR flag (NAL 5) and the encoded size. `RealCar.stage_row` turns it into debug.csv columns (`cap_seq`, `cap_fidx`, `cap_idr`, `cap_bytes`, `cap_skipped`, `cap_dropped`, `rx_cts_ms`, `ms_decode`, `ms_publish`, `ms_wait`, `ms_copy`, `ms_step`, `ms_send`, `ms_rx_to_send`); the web session writes them for `--source real`, and `real_check latency` prints the table and checks per flip that flip -> arrival + laptop stages = flip -> in loop. `rx_cts_ms` minus its minimum is the WiFi / queueing jitter per frame.

Stage table, offline soak (`real_soak`, fake car replaying `car_floor1_aus.bin`, Pipeline.step on every frame, 4 busy processes, 300 s, 7488 frames), ms p50 / p95:

| Stage | All | IDR (300) | P (7188) |
|---|---|---|---|
| decode (arrival -> decoded) | 3.0 / 5.3 | 7.3 / 10.3 | 3.0 / 4.9 |
| publish (BGR + shared memory) | 2.3 / 3.5 | 2.6 / 4.0 | 2.3 / 3.5 |
| wait (published -> read) | 0.8 / 1.6 | 0.8 / 1.7 | 0.8 / 1.6 |
| copy (shared memory -> loop) | 0.35 / 1.0 | 0.35 / 1.2 | 0.35 / 1.0 |
| step (pipeline) | 5.5 / 13.2 | 4.9 / 11.9 | 5.6 / 13.3 |
| send | 0.13 / 0.2 | 0.12 / 0.15 | 0.13 / 0.2 |
| arrival -> command sent | 12.8 / 21.2 | 16.9 / 23.4 | 12.7 / 21.1 |

Arrival -> in the loop is ~6.5 ms p50 on this load (S13 estimate 8.2 / 21.2). The IDR costs ~4 ms more decode. The live split against the 168 / 196 ms (flip -> in loop) is measured in S13b with `real_check latency`.

**Latest-frame audit.**

| Buffer | Before | Now |
|---|---|---|
| OS socket `SO_RCVBUF` | 8 MB (~30 s of stream) | **512 kB** (`link.rcvbuf_kb`, ~2 s, > 7 IDRs); 300 s soak: 0 incomplete frames |
| Worker | BGR + publish for every decoded frame | decodes everything the socket holds, converts + publishes only the newest of the burst |
| Stale frames | arrival time only (a kernel backlog looks fresh) | `StaleGate`: a frame > 150 ms late by its car timestamp (`t_rx - cts` vs. its 10 s minimum) is decoded but not shown; a stale run > 0.5 s re-anchors (car clock jump) |
| `Reassembler`, 2-slot seqlock, control loop | not FIFOs | unchanged (OK) |
| Output queue (overlay / recorder / MJPEG) | up to 512 items for stream frames too | stream-only frames dropped once 4 wait (`stream_drops`); bundle frames still queue; `out_q` = deepest queue per second |

Injected-stall soaks (worker frozen, the socket keeps filling, 6 busy processes):

| Stall | Recovery to age <= 2 frames | Max frame age (car timestamp) | Not shown (stale / skipped) |
|---|---|---|---|
| 1.0 s every 5 s, first version (no gate, publish every 50 ms while draining) | <= 62 ms | **534 ms** (a mid-backlog frame was published) | 0 / 243 |
| 1.0 s every 5 s | 0 s (first frame after the stall is fresh) | 42.5 ms | 138 / 21 |
| 3.0 s every 8 s (longer than the buffer) | 0 s | 21.9 ms (gate off: 1.1 s) | 156 / 0 |

Pass: after every stall the age is back to <= 2 frames within 0.5 s (in fact at once), never a frame older than ~45 ms shown.

**Decoder knobs** (offline, 1500 frames of `car_floor1_aus.bin`, 1 thread, ms p50 / p95):

| Knob | Result | Decision |
|---|---|---|
| `flags=low_delay` | decode 1.15 / 2.2-2.6 both ways, 0 frames held back both ways | **not used** (no effect on Baseline) |
| `skip_loop_filter=all` | decode 1.0 vs. 1.3 (-0.3 ms) | **rejected** (< 2 ms; deblocking off could make block edges look like lines) |
| BGR for the scan band only (rows 410-720 from I420) | 2.3 / 3.1 vs. full BGR 0.45 / 0.8 (getting the YUV planes out of PyAV costs 2 ms) | **rejected** (slower) |
| `thread_count=1` | unchanged | kept |

The remaining publish cost (~2.3 ms) is BGR 0.45 ms + the 2.7 MB shared-memory copy; no knob saves >= 2 ms.

## 10. S13b: home board, stationary block (2026-12-03, car on its charger)

Board: white foam 70 x 100 cm, black marker lines, warped edges (centre flat). Tools: `real_check ... still N` (new: N s through `RealCar`, `.mp4` + PNG every 25 frames + stage CSV + rx jitter + `rc_stale`), `real_check latency`, `car_probe/car_stream_probe.py` (new). Raw files in `data/raw/s13a/` (`still1_*`, `still2_jitter_*`, `real_latency_s13b*`, `stream_probe.json`).

**Board measurements (tape, operator).** Road width between the two solid lines (dashed centre line in the middle): mostly **10 cm**, 9 cm min to 14-15 cm; the race track is hand-drawn in a similar range. Tightest bend (S-section) centre-line radius **~11.5 cm < R_min 0.13 m**: the car cannot follow the centre line there at any speed; the outer edge (~16.5 cm) leaves room for a wider line, so the controller must be allowed to cut wide. **For S14:** add a bend tighter than R_min to the sim track.

**Camera geometry (`still1`, 60 s, car on the dashed centre line of a straight, toothpicks across the road at 20 / 40 cm from the lens; provisional: warped board).**

| Quantity | Live 720p | `real.yaml` | How |
|---|---|---|---|
| Horizon row | **384.5 px = 0.534 H** (proc 192) | VP y 0.498 | solved from the two toothpick rows (477.5 / 431) for a flat ground plane |
| Focal length near the centre | **~581 px** (f x h = 1860 px cm with h = 3.2 cm) | | toothpicks |
| Pinhole HFOV from that f | ~95 deg | S14 range [105, 125] | the "120 deg" lens implies strong **barrel distortion**: edge lines bend, a VP fitted to the near lane lines comes out at 0.550 |
| Pitch | ~2.4 deg up (if the principal point is the image centre) | | (360 - 384.5) / 581 |
| Road width | k = width / (y - horizon) **~3.4** (rows 560-700) -> 3.4 x 3.2 cm = **10.9 cm**, matches the tape | k 2.47 (one lane, race-mat videos) | |
| Hood / bumper | **none**: the board reaches the bottom row | | |
| VP x | 0.517 | 0.524 | |

Proposed ROI (for `real_car.yaml`, wired in S13d): `roi_top` **0.50** (24 px / ~2.4 deg above the horizon at 720p; the current 0.514 leaves 1.4 deg), `roi_bottom` **1.0**. Scan rows from proc 205 (= 720p 410) look ~73 cm ahead, far beyond the ~7 cm the car travels in 170 ms at 0.4 m/s. Checkerboard calibration: not done (S14 keeps hfov [105, 125]; the distortion argues for a fisheye model when it is done).

**Exposure.** Band (720p rows 410-720) median V: **129** with a ceiling lamp in view (`still1`) vs. **158** without (`still2`, the room light off, same heading): the lamp in view darkens the board ~18 % (confounded with the room light change). Upper frame V 105 -> 94. **New:** the car's purple status LED lights the bottom ~70 rows of the board in a dim room (visible blue-purple tint): paper masks use saturation, so S13d must check the bottom scan band for false colour.

**Latency rerun with the stage split (`real_check latency`, 30 / 30 flips, 716 frames, 0 decode errors, `rc_stale` 0).**

| Segment | p50 | p95 | max |
|---|---|---|---|
| flip -> frame in the loop | **157.5 ms** | **194 ms** | 198 |
| flip -> frame arrival | 150.3 | 186.5 | 192 |
| arrival -> command sent (laptop, AC power) | 11.2 | 29.4 | |
| of which decode / publish / wait / copy / step / send | 2.8 / 1.7 / 0.8 / 0.4 / 5.3 / 0.1 | 8.8 / 3.9 / 1.7 / 1.1 / 13.7 / 0.2 | |

Stage sum residual 0.0 ms on every flip (arrival + laptop stages = in the loop; by construction this proves no hidden stage between arrival and the loop, not the camera part). ~140-150 ms of the total is on the car (camera + encoder + WiFi). Same as S13 (168 / 196) within flip-phase noise.

**Stale gate (150 ms by car timestamp) on healthy streams.** `rc_stale` = **0** in all three runs (60 s, 30 s, 300 s; 9498 frames). rx - car timestamp minus its minimum: `still1` p50 2.6 / p95 16.7 / max 62 ms; `still2` (battery) p50 9.1 / p95 18.0 / **max 110.7 ms** (1 frame > 100, 2 > 80, 6 > 50 in 7300). So no healthy frame was dropped, but the margin to 150 ms is ~40 ms on the worst frame: keep 150, do not lower it.

**Jitter rehearsal, 5 min (`still2_jitter`, laptop on battery).** 7300 frames, 24.3 fps, 0 incomplete, 0 decode errors, 0 stalls, 0 worker restarts. **The power plan was "Battery Optimizer", not Maximum Performance** (`powercfg /getactivescheme` at the start of the run): pipeline step **20.3 / 29.5 ms** vs. 5.3 / 13.7 on AC, arrival -> command **26.6 / 49.4 ms** vs. 11-15 / 27-29, and **181 frames (2.5 %) skipped** by the loop (`rc_dropped`; 0.6 % on AC). Race-day rule: AC power, or check `powercfg /getactivescheme` shows High / Ultimate performance before the run.

**`0x20` stream probe (`car_stream_probe.py`, 8 s per value, car still).** The unexplained payload field (app: 2) set to 2, 1, 3, 0, then 2 again: every value gives the same **1280 x 720, 25.0 fps, GOP 25**, 1.9-2.1 Mbit/s and the same replies (`a88a2000 0200 0000 0100`). **The field has no visible effect: the stream is fixed** (no resolution / bit-rate knob). **Telnet (port 23):** a Linux telnetd login prompt (`(none) login:`); not logged in (only car; fairness).

**car_hop fixes:** the first `netsh wlan connect` often does not take (twice today): it now retries at 10 s and 21 s; a missing SSID line during the switch no longer crashes the wait loop.

**Block 2: first driving clip (2026-12-03 20:35, board weighted flat, manual through the web app, `car_hop -ServeS 240`).** `races/web_manual_20261203_203512` (gitignored): 131 s, 3271 debug rows, **24.9 fps, 0 dropped, rx jitter p50 5.8 / p95 13.2 / max 48.5 ms (0 stale)**, arrival -> command 6.0 / 11.1 ms (AC power). Content: straights, S-bends, the loop, off-board views, the car lifted by hand ~55-65 s, a ceiling lamp in view ~120 s; first drives by the operator (practice quality, still useful as S13d data). **The time-boxed server was force-stopped while recording, so both mp4s lost their `moov` index.** Recovered as `original.m4v` / `overlay.m4v` (the `mdat` MPEG-4 Part 2 stream + the VOL header from `still1.mp4`, same writer and size): 3284 / 3293 frames, last frame damaged (`NOTE.txt` in the bundle). Fix: `car_hop -ServeS` now posts `stop_record` + `kill` and waits 8 s before stopping the server (offline test: readable mp4 + `summary.json`).

**Block 3 (20:49, `car_hop -ServeS 225 -Beeps '20:1,110:2,210:3'`: offline beeps cue the driver, then the script posts `stop_record` + `kill` and stops the server; both bundles closed cleanly with `summary.json`).** Clip A `web_manual_20261203_204940`, **board weighted flat**: 103 s, 2569 frames, 25.0 fps, 0 dropped, rx jitter p95 12.1 / max 99.8 ms; feet and the weights in the scan band (clutter for S13d), hold-out candidate. Clip B `web_manual_20261203_205131`, **board warped as found**: 27 s, 669 frames, 25.1 fps, 0 dropped, jitter max 24 ms. Rx jitter stayed under the 150 ms stale gate in every drive (max 99.8 ms).

**S13b dataset for S13d:** flat 131 s (clip 1, recovered `.m4v`) + 103 s (clip A); warped 27 s (clip B); stationary 60 s (`still1`, lamp in view) + 300 s (`still2_jitter`, lamp off). All 720p from `RealCar` with stage columns in debug.csv.

**Lens calibration (21:13, `real_check still 90` + `car_probe/calib_checker.py`; 9 x 6 inner-corner checkerboard, 20 mm squares, on an iPad at 15-40 cm; car on its charger).** 2226 frames, checkerboard found in 488 of the 557 tested, 37 views selected (up to 3 per image cell / size bin).

| Model | RMS | fx / fy | cx / cy | Distortion | HFOV (image edges) |
|---|---|---|---|---|---|
| Pinhole + k1 k2 p1 p2 k3 | 0.256 px | 569.6 / 569.8 | 626.8 / 337.7 | -0.173, 0.031, ~0, ~0, -0.002 | **113.3 deg** (from fx alone 96.7) |
| Fisheye (k1-k4) | 0.255 px | 569.9 / 570.2 | 626.6 / 337.6 | 0.164, -0.010, -0.054, 0.033 | **113.6 deg**, VFOV 68.4 deg |

- The two models agree; the lens is the "120 deg diagonal" class (113 deg HFOV, as estimated in S13a). **For S14: `hfov_deg` ~113 (range [110, 117]) with this barrel distortion**, not a pinhole at 113 deg (a pinhole with f 570 is 97 deg); the sim camera should apply k1 -0.17 or render with the fisheye model.
- Principal point **22 px above the image centre** (cy 337.7) and 13 px left.
- **Horizon and pitch with distortion corrected:** the toothpick rows undistort to 479.1 / 431.5 -> horizon **383.9 px (0.533 H)**, f x h = 1903 -> h = **3.34 cm** (ruler 3.2 cm: the toothpick distances agree within ~4 %). The optical axis is **4.6 deg above the horizon** (horizon 46 px below the principal point; the 2.4 deg estimate assumed cy = 360).
- **Coverage gap:** all views sit in the top half of the image (rows 0-360); the scan band (rows 410-720) is covered only through the radially symmetric model (radius covered up to ~600 px; the bottom corners are at ~730 px). A short second run with the checkerboard lying flat on the floor in front of the car would close it.
- **Second run (21:24, car raised ~15-20 cm on books, checkerboard held below the camera, 60 s):** 210 detections; combined with run 1: 698 detections, 51 views, **62 % of the image covered** (rows 360-540 now included; the bottom quarter, the floor 5-12 cm ahead, still not). Combined: pinhole RMS 0.286 px, **fx / fy 572.1 / 572.3, cx / cy 627.9 / 337.3, k1 -0.172, k2 0.031, k3 -0.003, HFOV 113.0 deg**; fisheye 113.3 / VFOV 68.0 deg. The parameters moved < 0.5 % from run 1 alone, so the model holds in the newly covered rows. **Use the combined values** (`data/raw/s13a/calib12_result.json`).

**Warped-board drive (21:33, `-ServeS 215 -Beeps '20:1,200:3'`).** `web_manual_20261203_213331`, **board warped as found**: 192 s, 4764 frames, 24.9 fps, 0 dropped, rx jitter p95 14.2 / max 46.3 ms; ceiling lamp in view ~12 / 48 / 108 / 156 s (the whole frame darkens: auto-exposure, as predicted above), lifted by hand ~24 / 120 / 168 s.

**Final S13b dataset (all 720p through `RealCar`, stage columns in debug.csv, `NOTE.txt` per bundle):**

| Clip | Board | Length | Use |
|---|---|---|---|
| `web_manual_20261203_203512` (recovered `.m4v`) | flat | 131 s | train / label |
| `web_manual_20261203_204940` | flat | 103 s | **hold-out** |
| `web_manual_20261203_205131` | warped | 27 s (ends when the car fell off) | robustness |
| `web_manual_20261203_213331` | warped | 192 s | robustness, lamp-in-view exposure |
| `data/raw/s13a/still1`, `still2_jitter` | flat, stationary | 60 + 300 s | geometry, exposure |
| `data/raw/s13a/calib1`, `calib2` | checkerboard | 90 + 60 s | lens calibration |

Stale gate: 0 healthy frames dropped in every run of the session; the worst rx jitter was 110.7 ms (laptop on battery), 99.8 ms in a drive.

## 11. S13d: perception on the S13b board recordings (2026-12-03, offline)

**Labels.** `python -m app.tools.label_board` (method of `label_paper`, S9c): 22 frames from the S13b clips, 21 usable (one with the car across the lane), 54 labelled centre rows at proc rows 335 / 290 / 245, width scale from the snapped edges with the S13b horizon (proc row 192). Calibration: `203512` (flat, 6 frames) + `213331` (warped, 6); **hold-out: `204940`** (flat, 9). Labels in `data/frames_board/labels.json`, PNGs gitignored (room in view).

**Score** (`python -m app.tools.eval_paper --board`, `real.yaml` unchanged, `polarity: auto` settles on `dark_on_light` in every clip). Error = |centre - label| / lane width at that row:

| | single frame median / p95 / max | filtered median / p95 / max |
|---|---|---|
| calibration (n = 33) | 1.2 / 20.7 / 58.9 % | 1.2 / 5.3 / 30.3 % |
| hold-out (n = 20) | 1.2 / 12.2 / 50.2 % | **0.9 / 6.1 / 7.4 %** |

| Clip | Frames | tier 0 | held (tier 3) | detector ms p50 |
|---|---|---|---|---|
| `203512` flat | 3284 | 86.3 % | 7.8 % | 10.7 |
| `204940` flat, hold-out | 2569 | 77.6 % | 12.8 % | 9.2 |
| `213331` warped | 4764 | 80.1 % | 14.4 % | 8.7 |

- The worst rows are sharp bends on the loop (`213331_0400`, `204940_0250`, `203512_1125` far row), where the centre line runs nearly along the scan rows.
- **Horizon A/B:** `vp_y` 192 (the S13b horizon) instead of 179 (`real.yaml`, dark-mat videos): filtered p95 5.8 -> 5.3 %, max 30 -> 12.5 %, but the hold-out median 0.9 -> 2.1 % and single-frame max 86 %. Mixed, and it would move the dark-mat golden: **`real.yaml` unchanged**; the width model is learnt online on paper anyway (S9c). Revisit with the race-mat recordings (S13r).
- Every held stretch is <= 5 frames: the filter rejects a jump for `max_rejects` 3 frames and then re-locks, and the detector almost always returns a line. Held % therefore counts rejections, not frames without lines.

**IDR verdict: no effect, no 1 Hz perturbation needed** (`python -m app.tools.idr_effect` on `204940`, `205131`, `213331`; 221 IDR frames with both frames tier 0). The frame difference steps up every 5 frames (phases 0 / 5 / 10 / 15 / 20 from the IDR: p50 ~3 vs 0.3-1.3 grey on the other phases, also with the car still), consistent with the 30 -> 25 fps skip, and the IDR always lands on such a frame. IDR vs P frames on the same phase: frame difference 1.11x, paper level step equal (1 V p50), raw near-row centre step 0.70x p50 / 1.22x p95, width step 1.15x / 0.99x. So the "1 Hz IDR spike" of S13c-a is one of five equal steps per GOP, and none of them moves the detection beyond motion. Caveat: the recordings are the recorder's MPEG-4 re-encode, not the raw H.264 (the 5-frame step survives it). For S14's noise model: the 5-periodic 67 ms gap matters, the IDR does not.

**ROI: not wired in (not needed).** The detector reads only proc rows 205-353 (scan rows 207-351 +- band 2), inside the S13b ROI [0.50 H, 1.0 H) = [180, 360) and with no hood in view, so zeroing rows outside it changes no pixel the detector sees (VP, `camera_model.py`, BEV and the golden stay bit-exact trivially). `app/tests/test_board_roi.py` fails if a config change ever reads outside the ROI or within 8 px (warped-board pitch, ~1.6 deg) of the horizon. **Lookahead:** the farthest scan row (207, 15 px below the horizon) sees ~0.6 m ahead on flat ground (0.4-1.3 m with +-8 px pitch bounce; pinhole, h 3.2 cm, fx 286 at proc), the nearest (351) ~6 cm. At 1 m/s x 0.17 s latency the car moves 0.17 m, so bend entries are seen well before the latency horizon.

**Worker-side conversion / downscale: not kept.** Resizing 720p -> 360p costs 0.20 ms (INTER_AREA) and a 720p copy 0.13 ms vs 0.03 ms at 360p: moving the resize into the worker saves < 0.5 ms of the loop, below the 2 ms bar, and the recorder / overlay write the full 720p frame. Band-only BGR was already slower in S13c-a (+1.8 ms). `skip_loop_filter` (-0.3 ms, S13c-a) not tested for label error: there is no raw H.264 of the board (the recordings are re-encoded); below the 2 ms bar anyway, so dropped.

**In-band clutter** (filtered centre drawn on every 2 s of `204940` and every 4 s of `213331`):
- Feet, hands and the wood weights in the scan band mostly do **not** produce holds; in ~4-5 of 52 hold-out tiles they produce a **wrong tier-0 line** (along the board's outer edge or a hand / foot edge), accepted after the 3-frame gate. The same at the board edge when the car faces off the board (the outer solid line is taken as the centre).
- Car lifted by hand (purple LED, hand filling the frame): a tier-0 line on the hand edge (harmless while lifted, but the filter carries it for a few frames after set-down).
- Ceiling lamp in view (whole frame darkens): held (tier 3), the safe outcome.
- **For S14 / S15:** keep the scan band clear of feet and objects during the race (operator rule); a "paper fraction in the band" plausibility check before accepting a tier-0 line is a candidate for a later card if the race mat shows the same.

## 12. S13d-b: race-day clutter guard (2026-12-04, offline)

**False-lock score.** Every 25th frame of the hold-out clip `204940` (103 frames) was judged by eye; 17 show no road centre in the scan band (the car faces the floor beyond the board edge, or is lifted by hand). An accepted measurement (tier 0-2) on one of them is a false lock; a hold is right. The set is `OFFBOARD` in `app/tools/label_board.py` (`"offboard"` in `labels.json`); `python -m app.tools.eval_paper --board` prints the count. **Baseline: 10 false locks = 9.7 %** of the sampled frames (S13d's ~8-10 %). All 10 are off-board frames, not feet on the road: 6 come from single-edge centres (the board's outer edge, the centre one lane width away lands on the floor), 4 from dash chains of dark marks on the floor.

**Cause.** The floor is about as bright as the paper (V 140-200 vs 180-240), so the global road test (V >= 0.8 x the paper level) accepts it as road. Measured on hand-picked regions: open paper V / band p90 >= 0.91 (p10), floor median 0.70-0.89; paper neutral (S ~5) or bluish at the vignetted sides (H 105-115, S 22-54), floor warm (H 22-33, S 16-30).

**Guard (`paper_guard`, on in `real.yaml`, dark_on_light only).** Paper = V >= 0.7 x the scan band's 90th percentile of V (local, not global; floored at 0.8 x the brightest band's, because a band with no paper in it would otherwise take the floor as its level) and not warm (H 5-55 with S >= 6). The warm test is dropped when the paper itself reads warm: the warm share of the paper-level pixels, median over the first 5 frames after `reset()` (the car starts on the board), is >= 0.2. The S9c mat needs this (far rows H 15-24). A detection is dropped (the filter holds) when the windows of +-0.15 lane widths around its centre, on the scan rows the centre crosses (line pixels left out), are less than 50 % paper.

| | false locks (204940) | filtered median / p95 / max, hold-out | held 204940 / 203512 / 213331 | detector time, paired |
|---|---|---|---|---|
| S13d detector | 10 (9.7 %) | 0.9 / 6.1 / 7.4 % | 12.8 / 7.8 / 14.4 % | |
| guard, first version (level floor off, warm S >= 12) | 5 (4.9 %) | 0.9 / 6.1 / 7.4 % | 19.2 / 14.3 / 17.7 % | +0.74 ms p50 |
| **guard, final** | **4 (3.9 %)** | 0.9 / 6.1 / 7.4 % | 19.8 / 15.4 / 18.9 % | **+0.51 ms p50** (204940, interleaved, on AC) |

**Objects in the scan band** (feet, shoes, hands, wood weights; `OBJECTS` in `label_board`, judged by eye). "No-road" frames show no road centre past the object, so an accepted measurement is a wrong lock. "Road" frames show the road beside or past it, so a hold there is a lost frame. In every no-road object frame the car is at the board edge facing the object; with the car on the road, an object in the band did not disturb the line in any labelled frame.

| | 204940 (beige floor, feet): wrong locks / held road | 213331 (grey floor, shoes, dim): wrong locks / held road |
|---|---|---|
| S13d detector | 8 of 13 / 0 of 6 | 31 of 39 / 2 of 18 |
| guard, first version | 2 of 13 / 0 of 6 | 25 of 39 / 2 of 18 |
| **guard, final** | **1 of 13 / 0 of 6** | **21 of 39 / 2 of 18** |

In 213331 the paper is dim (V 160-200) and the grey floor reaches 0.8-0.9 of it with low saturation (S 4-30, H 27-50), so the pixel test is at its limit there. Most of the remaining 21 lock onto the board's edge line seen from the margin, with paper on both sides.

- The extra holds are the clutter now held: on `204940` held is 9.7 -> 10.4 % on road frames (more than 12 frames from an off-board label) and 28.7 -> 64.0 % in the off-board stretches. Every new held stretch of >= 5 frames on `203512` / `213331` and on S9c clip 4 (7.3 -> 13.6 %), checked by eye, shows floor, a hand, the ceiling or the car lifted. The one exception is a short road bend at `213331_2745`.
- S9c paper clips (`eval_paper`): single-frame and filtered errors identical to the S13d detector; held changes +0.0-1.3 points on clips 5-8. Dark-mat golden and Gate 2a bit-identical (the guard only acts once polarity is dark_on_light). Single-frame scores on the board labels unchanged.
- **Not kept:**
  - Paper check on both sides of each run and around each dash component (the card's per-edge check). It removed no false lock (5 with or without it), and without the centre check it raised them to 14.
  - Brightness alone (rel 0.8-0.9: 7-13 false locks, holds up to 24 %).
  - Chroma relative to a learnt paper colour: bright paper is neutral, so it failed the paper in mid-image.
  - Lane-width check: the false locks' near-row widths (232-378 px) lie inside the road frames' (199-601 px), because they come from the filter's width prior.
- **Race-day safety (tests in `test_clutter_guard.py`):**
  - Gating: the guard runs only when polarity is decided as paper (fixed in the config, or auto after its vote), never on auto's per-frame guess. On the dark mat it computes nothing, and detections are bit-identical with it on or off.
  - Floor colour: wood or another warm floor is rejected by the warm test, and a darker grey floor by brightness when some paper is in view. A bright grey / white floor, a view with no paper on the near rows, or a start-up facing mostly wood (warm test switched off) all give no extra holds: the guard can only fail towards doing nothing.
- **Option, off:** `guard_sides` (each half window on its own, 0.6 lane widths) gives 3 false locks (2.9 %) but road holds 9.7 -> 12.5 %.
- **Open:**
  - The remaining 5 are a dash chain on the board's own outer edge line seen from outside, with paper on both sides (2500, 2525, 475), and re-locks while the car is lifted (525, under the purple LED) or faces an open board corner (900). A paper test cannot reject them; the operator rule stands: keep the scan band clear and set the car down on the road.
  - The end-to-end laptop p50 / p95 (S13b 11 / 29 ms) and the 25 fps frame rate were not re-measured live (no car this session). +0.51 ms p50 is ~1 % of a 40 ms frame. Re-check in S13r.
