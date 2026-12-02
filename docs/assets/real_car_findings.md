# Real-car findings (S13a)

Hands-on findings for the physical car ("FPV CAR HD720", manual NO.6401/6405/6406), measured on 2026-12-02 from the Windows laptop. S13 builds `RealCar` and `car.yaml` from this note. Status per item: **measured**, **inferred** (from one capture, still to confirm on the car), or **open**.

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

### Live arrival at the laptop

Live arrival at the laptop (measured, 3 runs, 12–40 s each): 25.0 fps, frame gap p50 33.3–33.7 ms, p95 ~70 ms (one 25 fps frame late), max 345 ms in a clean run.

A frame is complete when its fragment lengths add up to the total frame length. The decoder must start at an IDR (the first 1–2 P frames before it are dropped).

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

**Failsafe timeout ≈ 0.9 s** (phone video of `car_cmdlat.py` run 1, 30 fps): after 2 s of throttle +20 the laptop stopped sending; the first red-screen frame is at 102.058 s, the LED is still lit at 102.894 s and off from 102.927 s, so LED-off comes 0.84–0.90 s after the red screen. The last packet left 0–50 ms before the red screen was drawn, and display lag adds about one refresh, so the control timeout is ≈ 0.85–1.0 s after the last packet (likely a 1 s firmware timer). The LED stays off for the rest of the 8 s silence and is back on in the first frame after control resumes (≤ 33 ms). Whether the motor cuts at the same moment as the LED was not resolved at 30 fps (open). For S13: a dropped link stops the car after ≈ 1 s; at race speed that is the worst-case runaway distance, so the kill switch must still send neutral actively, not just stop sending.

Car LED (observed): **blinking white** = no controller (also while the laptop streams video without sending control packets); **purple** = control packets arriving on UDP 23458 (laptop or app). It is a visible "control link alive" check for race-day setup and for timing the failsafe.

Video does not need control packets: frames kept arriving at 25 fps while no control was sent (150 frames in 6 s); only the 1 Hz `0x20` packet on UDP 23459 was sent.
In the capture (app rate setting 30 %) CH1 spans `0x5a`–`0xa6` and CH2 `0x5f`–`0xa5`, i.e. **±38 around 0x80 = 30 % of 128**: the rate limit is applied by the app inside the packet, so the laptop can command the full range (100 % assumed `0x00`–`0xff`, open).

## 5. Tools and raw data

Scripts in `app/tools/car_probe/` (investigation only, not the S13 `RealCar`). `car_hop.ps1` joins the car AP, runs one probe and always returns to the home WiFi (the laptop has no internet while on the car AP): `car_failsafe.py` (channel / failsafe), `car_latency.py` (screen-flip camera latency, PyAV single-thread), `car_cmdlat.py` (command latency + failsafe timeout, filmed by a phone in slow motion), offline `pcap_dump.py`, `vid_parse.py`, `buffering_test.py`, `decode_bench.py`. Raw captures (app pcap, video, frames that show the room) stay local in `data/raw/s13a/` (gitignored).

Next measurement (planned): phone slow motion (240 fps, ~4 ms per frame) filming the laptop screen, the wheels and the LED while `car_cmdlat.py` runs: screen WHITE = command sent (6 × steer right +38, 6 × throttle +20), RED = control packets stopped. Gives command latency (screen → wheel motion, p50/p95; biased low by the display lag, ~1 screen frame) and the failsafe timeout (red → LED leaves purple, red → wheels stop). Use the phone's per-frame timestamps, not a nominal fps; copy the original file (not via WhatsApp).

Run 1 (2026-12-02, `cmdlat1.mp4`): the phone recorded **normal video at 30 fps** (3519 frames, 33.4 ms median step), handheld, with the car held in the hand in front of the screen. Screen steps line up with the probe log to one frame (video time = log time + 47.50 s for all 28 steps). The failsafe timeout came out of it (§4). **Command latency did not:** the front wheels are ~40 px in the frame, so steering is not visible; on the rear wheel a frame-to-frame rim-pattern score separates spinning (0.4–0.7) from still (~0.1), but each full-screen black → white flip changes the phone's exposure, the moving camera breaks the wheel tracking, and at 33 ms per frame the start of spin is not resolvable. Rerun (run 2) with: the phone's **Slow motion mode** (not normal video), phone on a stand, car resting on a box with the wheels free (not held), a strip of white tape on one rear tyre, the screen and the wheels close up in the same frame; `car_cmdlat.py` now keeps the screen mid-gray and flashes only a small corner patch, so the exposure does not jump.

## 6. Open (next S13a steps)

- [x] Which channel is throttle and which is steering, and their sign (§4).
- [ ] Full range at 100 %: do values beyond ±38 move further?
- [x] Failsafe exists: the car stops when control packets stop; video needs no control keepalive (§4).
- [x] Failsafe timeout in seconds: LED off ≈ 0.9 s after the last packet (§4); motor cut vs. LED not resolved yet (run 2).
- [ ] Gyro: yaw-rate mode or wheel-angle mode; can it be switched off (bytes 12/13?).
- [x] Camera latency p50 / p95 on the S13 decode path: 157 / 180 ms (§3).
- [ ] Command latency (control step → visible motion): run 1 was 30 fps handheld and could not resolve it; run 2 in Slow motion mode with the fixed setup (§5).
- [x] Decode ms per frame (CPU, §3); hardware decode not needed.
- [ ] 60 s jitter run without beeps; WiFi power-saving on vs. off; Telnet (port 23) left unexplored.
