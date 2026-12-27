"""S14y12: the new car (same model as the old own car): one block that measures it against the old car's numbers.

    .\\app\\tools\\car_probe\\newcar_block.ps1            # the real car: WiFi hop, block, home WiFi again
    .\\app\\tools\\car_probe\\newcar_block.ps1 -DryRun    # the same sequence on the sim car, WiFi untouched

On the pink board, phone filming from above for the whole block. The car drives with the current
`app/real/config/real_car.yaml` mapping (the old car's), so every number compares straight with the old car:
 1. board    standing in a lane, 15 s: what the camera sees (tilt / height) against 20261213_115904/board;
 2. start    wheel straight, speed +1 % every 0.4 s from 10 %, stopped at the first motion: the lowest command
             that moves (old car: crawl at 16-17 %, moving from ~18 %);
 3. straight 18 / 22 / 26 %, 2 s each, along the board: speed per command (phone) and drift (steer trim);
 4. circles  full lock left / right at 16 %, 15 s (old car 20261213_131059: R 12.4 / 12.1 cm, 7.0 / 8.6 cm/s,
             yaw 33 / 41 deg/s), then the same at 22 %: the radius at a speed that moves, and slip.
Block 2 (`newcar_block.ps1 -Block2`, 2026-12-21; block 1 showed a drift to the right and a wide left lock):
 5. trim     the same straight at 22 %, 4 s, with the wheel 0 / 5 / 10 CH1 units left of the middle: which
             "middle" drives straight (-> `steer_trim`); also a longer look at the straight speed;
 6. circles22  full lock left / right at 22 % only (stopped by mistake in block 1).
Block 3 (`-Block3`; block 2: 5 units did nothing, 10 only a third): `trim` with 12 / 16 / 20 units, then
 7. lap      the car drives itself on the pink track, 60 s, profile s14y10, cap 30 %, mapping unchanged: does it
             get through the U-turns? Space ends only the lap.
Block 4 (`-Block4`; block 3: trim about -11, the car stopped in the second U-turn because a hold at 16 % crawls):
one lap stage per profile, s14y10 then s14y10_hold19 (hold at 19 %), with this car's own mapping (`cars:`).
Block 5 (`-Block5`; block 4 left the board twice at the end of a U-turn hold): one 150 s drive, s14y10 with the two hold rules.
Block 8 (`-Block8`, S14y16): the trial drive of `s14y10b_u2hold` (a right hold that runs out in U2 goes on to 3.2 s), 270 s of
driving at most and the whole block under 6 min. Space right after an exit in U2: the car stops, the log is read at once and the
screen says whether the longer hold was on just before (during the drive nobody can see it). One exit in a longer hold closes the rule.
Count the U2 passes on the video: the log cannot tell them (a slow lap has three long right locks, not two; 2026-12-27).
`--wait-car` (newcar_block.ps1, after all its checks and before the WiFi hop): the screen says to switch the car on only now, and
goes on by itself once the car's network is in range. The battery must not run while the computer checks.
The trim stage counts from the middle of the mapping in use.
The screen says in Hebrew what to do and what is being checked; nothing goes on until Enter. Space / Esc = stop now (ends the block).
Bundles in races/newcar/<time>/<stage>/; offline: `python -m app.tools.newcar_report races/newcar/<time>`.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from app.telemetry.recorder import RaceRecorder
from app.tools.pink_block import MAX_CAP, Block, BlockUI, SimLive, make_pipe, mmss
from app.training import sysid as S
from app.training.sysid import Abort

STRAIGHTS = (18.0, 22.0, 26.0)
CIRCLES = (16.0, 22.0)
MAX_SPEED = 26.0                       # % : a measurement, never a fast drive (the board is 100 x 70 cm)
STRAIGHT_S = 2.0
CIRCLE_S = 15.0
RAMP = (10, 26, 0.4)                   # start stage: from, to (%), seconds per step
TRIMS = (0, -5, -10)                   # CH1 units added to the middle, - = left (block 1: ~5 deg/s right, about 6 units)
TRIM_SPEED, TRIM_S = 22.0, 4.0
STAGES = ("board", "start", "straight", "circles")
EXTRA = ("trim", "circles22", "lap", "u2trial")    # blocks 2, 3 and 8
BLOCK2 = ("trim", "circles22")
LAP_S, LAP_CAP, LAP_PROFILE = 60.0, 30.0, "s14y10"
TRIAL_BLOCK_S = 345.0                  # block 8: no driving later than this after the block began (the 6 min of a battery)
TRIAL_MIN_S = 20.0                     # less driving time than this left: not worth another start
TRIAL_NEAR_S = 10.0                    # a longer hold this long before the stop key belongs to the same U (a lap takes ~15 s)
WAIT_CAR_S = 600.0                     # --wait-car: the car's network did not show up for this long -> no hop, no drive
SCAN_S = 4.0                           # a WiFi scan takes Windows up to 4 s; the list from before it can be minutes old
FILM = "הטלפון מצלם וידאו מלמעלה, כל הלוח בתמונה."


def networks() -> list[str]:
    """Names of the WiFi networks in range as Windows lists them ([] also when it may not list them)."""
    try:
        out = subprocess.run(["netsh", "wlan", "show", "networks"], capture_output=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return re.findall(r"^SSID \d+ : (\S.*?)\s*$", out.decode("utf-8", "replace"), re.M)


def wifi_scan() -> None:
    """Ask Windows for a fresh WiFi scan; returns at once. Best effort: without it the list is only older."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes
    try:
        wlan = ctypes.WinDLL("wlanapi")
    except OSError:
        return
    handle, version, found = wintypes.HANDLE(), wintypes.DWORD(), ctypes.c_void_p()
    if wlan.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(handle)):
        return
    try:
        if wlan.WlanEnumInterfaces(handle, None, ctypes.byref(found)):
            return
        for i in range(wintypes.DWORD.from_address(found.value).value):      # 8 bytes, then 532 per interface, its GUID first
            wlan.WlanScan(handle, ctypes.c_void_p(found.value + 8 + 532 * i), None, None, None)
        wlan.WlanFreeMemory(found)
    finally:
        wlan.WlanCloseHandle(handle, None)


def wait_car(ui, name: str, drive_s: float = 0.0, listed=networks, scan=wifi_scan) -> int:
    """All checks are done: the operator switches the car on now. 0 = a network that starts with `name` is in range, or Enter
    (go on anyway); 1 = the stop key, or nothing for `WAIT_CAR_S`: no WiFi change, no drive."""
    drive = f"הנסיעה עצמה: עד {mmss(drive_s)} דקות.\n" if drive_s > 0 else ""
    ui.show("עכשיו להדליק את הרכב", f"הבדיקות במחשב נגמרו.\nהמחשב יתחבר לרכב לבד, תוך כחצי דקה.\n{drive}"
            "הרכב דלוק כבר דקה ולא קורה כלום? ללחוץ Enter", "Switch on the car now.")
    ui.poll_enter()                                            # forget an Enter from before this screen
    found, over = threading.Event(), threading.Event()

    def look():                                                # in a thread: a WiFi service that does not answer must not hold up the keys
        k = 0
        while not over.is_set():
            if k % 8 == 0:
                scan()
            if k >= 4 and any(n.startswith(name) for n in listed()):
                found.set()
                return
            k += 1
            over.wait(SCAN_S / 4)
    threading.Thread(target=look, daemon=True).start()
    end = time.perf_counter() + WAIT_CAR_S
    try:
        while time.perf_counter() < end:
            if ui.poll_abort():
                ui.show("נעצר", "לא הייתה נסיעה. לכבות את הרכב.", "Stopped.")
                return 1
            if found.is_set() or ui.poll_enter():
                ui.show("מתחברים לרכב", "בערך 20 שניות. להניח את הרכב על המסלול.", "Connecting.")
                return 0
            time.sleep(0.05)
        ui.show("הרכב לא נמצא", "לא הייתה נסיעה. לכבות את הרכב.", "No car.")
        return 1
    finally:
        over.set()


def long_holds(bundle: Path) -> dict:
    """What the longer hold (`et_ext`) did in one recorded drive: `holds` = [{t0, t1, past, to, before_end}] (`to`: pass = the
    lane was found, stop = it ran out too, cut = the drive ended in it), `run_outs` = times of the right holds that stopped at
    2.0 s without it."""
    with open(bundle / "debug.csv", newline="", encoding="utf-8") as f:
        rows = [(float(r["time"]), r["et_mode"], float(r["et_turn"] or 0), float(r.get("et_ext") or 0) > 0)
                for r in csv.DictReader(f) if r.get("et_mode")]
    end = rows[-1][0] if rows else 0.0
    holds, outs = [], []
    for i, (t, mode, turn, ext) in enumerate(rows):
        if ext and not (i and rows[i - 1][3]):
            j = i
            while j + 1 < len(rows) and rows[j + 1][3]:
                j += 1
            holds.append({"t0": round(t, 2), "t1": round(rows[j][0], 2), "past": round(rows[j][0] - t, 2),
                          "to": rows[j + 1][1] if j + 1 < len(rows) else "cut", "before_end": round(end - rows[j][0], 1)})
        if i and mode == "stop" and rows[i - 1][1] == "hold" and rows[i - 1][2] > 0 and not rows[i - 1][3]:
            outs.append(round(t, 2))
    return {"seconds": round(end, 1), "holds": holds, "run_outs": outs}


class NewCarBlock(Block):
    LAP_TEXT = ("מה בודקים: האם הרכב עובר לבד את פניות ה-U.\n"
                "להניח בנתיב של הצד הארוך הישר, נוסעים עם כיוון השעון.\n"
                "נעצר 5 שניות או ירד מהלוח? להחזיר לתחילת הצד הארוך.\nידיים ורגליים מחוץ לתמונה. רווח = סיום ההקפה.")

    def __init__(self, car, ui, out_dir: Path, straights=STRAIGHTS, circles=CIRCLES,
                 straight_s: float = STRAIGHT_S, circle_s: float = CIRCLE_S, trim_s: float = TRIM_S,
                 trims=TRIMS, laps=(), cap: float = LAP_CAP):
        super().__init__(car, ui, out_dir, speed=16.0, drive_s=circle_s, cap=cap)
        if not all(-40 <= u <= 0 for u in trims):
            raise ValueError("trims must be in -40..0 CH1 units")
        self.trims, self.laps = tuple(trims), tuple(laps)      # laps: (profile, pipeline)
        if not all(0 < v <= MAX_SPEED for v in (*straights, *circles)):
            raise ValueError(f"speeds must be in (0, {MAX_SPEED:.0f}] %")
        self.straights, self.circles, self.straight_s = tuple(straights), tuple(circles), float(straight_s)
        self.start_onset: int | None = None
        self.trim_s = float(trim_s)
        self.trial: dict | None = None                         # block 8: what the longer hold did, for block.json

    def record(self, name: str, dur: float, wheel: float = 50.0, speed: float = 0.0, on_frame=None) -> str:
        """As Block.record, plus the wall clock of the start: matches the stage to the phone video."""
        clock = time.strftime("%H:%M:%S")
        try:
            return super().record(name, dur, wheel, speed, on_frame)
        finally:
            self.stages[-1]["clock"] = clock

    def start(self) -> str:
        """Speed +1 % per step, wheel straight, until `ONSET_RUN` frames in a row move (sysid's rule)."""
        if not self.ready("start", "מאיזו מהירות הרכב זז", "להניח את הרכב באמצע הלוח, פונה לאורך הלוח.\n"
                          "הוא יזוז רק כמה סנטימטרים ויעצור.", "Start test.", self.lead):
            return "skipped"
        self.ui.show("הרכב יזוז מעט קדימה", "רק כמה סנטימטרים. לא לגעת בו.", car=True)
        lo, hi, step_s = RAMP
        lim, run = S.onset_limit(self.noise), [0]

        def onset(score):
            run[0] = run[0] + 1 if score > lim else 0
            return run[0] >= S.ONSET_RUN
        self.rec = RaceRecorder(self.dir / "start", 25.0, self._size, write_overlay=False)
        res, t0 = "no_motion", time.perf_counter()
        try:
            for v in range(lo, hi + 1):
                self._set(50.0, float(v))
                r = self.pump(step_s, onset)
                if r != "done":
                    res = "moved" if r == "early" else r
                    self.start_onset = v if r == "early" else None
                    break
            self._set(50.0, 0.0)
            self.pump(1.0)
        finally:
            self._set(50.0, 0.0)
            rec, self.rec = self.rec, None
            rec.close({"stage": "start", "result": res, "onset": self.start_onset, "limit": round(lim, 3)})
            self.stages.append({"stage": "start", "result": res, "onset": self.start_onset, "limit": round(lim, 3),
                                "frames": rec.frames, "motion": self.motion,
                                "seconds": round(time.perf_counter() - t0, 1)})
        self.ui.show("הרכב נעצר", f"זז ב-{self.start_onset}%" if self.start_onset else "לא זוהתה תזוזה", "Stopped.")
        self.pump(1.0)
        return res

    def straight(self, v: float) -> None:
        name = f"straight{v:.0f}"
        if not self.ready(name, f"נסיעה ישרה ב-{v:.0f}%", "להניח את הרכב בקצה הקצר של הלוח, באמצע,\n"
                          f"פונה לאורך הלוח. הוא ייסע ישר {self.straight_s:.0f} שניות.\n" + FILM,
                          f"Straight, {v:.0f} percent.", self.lead):
            return
        self.ui.show("הרכב נוסע ישר", f"{self.straight_s:.0f} שניות. לתפוס אותו אם הוא מגיע לקצה הלוח.", car=True)
        res = self.record(name, self.straight_s, 50.0, v)
        self.ui.show("הרכב נעצר", "הווידאו נקטע" if res == "video_lost" else "", "Stopped.")
        self.pump(1.0)

    def trim(self, units: int, k: int) -> None:
        from app.real.config import RealCarConfig
        wheel = 50.0 + units * 50.0 / RealCarConfig.from_yaml().mapping.steer_left_max
        name = f"trim{abs(units)}"
        how = "הגה באמצע, כמו היום" if units == 0 else f"הגה מוזז {abs(units)} יחידות שמאלה"
        if not self.ready(name, f"נסיעה ישרה {k} - {how}",
                          "מה בודקים: באיזה מצב הגה הרכב באמת נוסע ישר.\n"
                          "להניח באמצע הקצה הקצר, מכוון בדיוק לאורך הלוח.\n"
                          f"הוא ייסע {self.trim_s:.0f} שניות. להוציא ידיים מהתמונה.", f"Straight {k}.", self.lead):
            return
        self.ui.show("הרכב נוסע", "לא לגעת. לתפוס רק אם הוא עומד ליפול מהלוח.", car=True)
        res = self.record(name, self.trim_s, wheel, TRIM_SPEED)
        self.stages[-1]["trim"] = units
        self.ui.show("הרכב נעצר", "הווידאו נקטע" if res == "video_lost" else "", "Stopped.")
        self.pump(1.0)

    def circle(self, side: str, v: float) -> None:
        self.speed = v
        where = "מימין" if side == "left" else "משמאל"
        self.drive(f"{side}{v:.0f}", 0.0 if side == "left" else 100.0,
                   f"מעגלים {'שמאלה' if side == 'left' else 'ימינה'} ב-{v:.0f}%",
                   "מה בודקים: כמה חדה הפנייה בהגה מלא, וכמה מהר.\n"
                   f"להניח את הרכב 15 ס\"מ {where} לאמצע הלוח, פונה לאורך הלוח.\n" + FILM,
                   f"{side.capitalize()} circles, {v:.0f} percent.", self.lead)

    def u2_trial(self, dur: float) -> None:
        """Block 8: drive for `dur` s in all. After every stop key the log of that drive says whether the longer hold was on just
        before; the operator, who saw the car, goes on (Enter) or ends (Space)."""
        self.LAP_TEXT = ("להניח בנתיב של הצד הארוך הישר, נוסעים עם כיוון השעון.\n" + FILM + "\n"
                         "יצא ב-U2 (שני גלגלים קדמיים או אחוריים)? מיד רווח.\n"
                         "נעצר 5 שניות? להחזיר לתחילת הצד הארוך.\nידיים ורגליים מחוץ לתמונה.")
        self.DRIVE_TEXT = "לצפות בפנייה U2\nיצא שם מהמסלול? מיד רווח, ואז המסך יגיד אם ההארכה פעלה."
        profile, self.pipe = self.laps[0]
        t0, left, k = time.perf_counter(), float(dur), 0
        segs: list[dict] = []
        self.trial = {"segments": segs, "end": "time"}

        def time_left() -> float:
            return max(0.0, min(left, TRIAL_BLOCK_S - (time.perf_counter() - t0)))
        while True:
            k += 1
            name = f"lap_{profile}" + (f"_{k}" if k > 1 else "")
            res = self.lap(time_left, name)
            if res == "skipped":
                self.trial["end"] = "no_enter"
                break
            seg = {"stage": name, "result": res}
            try:
                seg.update(long_holds(self.dir / name))
            except (OSError, ValueError, KeyError) as e:       # no log = the longer hold may have been on: ask as if it was
                seg.update(seconds=self.stages[-1]["seconds"], holds=[], run_outs=[], log_error=f"{type(e).__name__}: {e}")
            segs.append(seg)
            left -= seg["seconds"]
            if res == "done":
                break
            if res.startswith("error"):
                self.trial["end"] = res
                break
            near = [h for h in seg["holds"] if h["before_end"] <= TRIAL_NEAR_S]
            go_on = time_left() >= TRIAL_MIN_S
            why = "הווידאו נקטע. " if res == "video_lost" else ""
            if near or "log_error" in seg:
                title = "ההארכה פעלה ממש לפני העצירה" if near else "הלוג לא נקרא: אולי ההארכה פעלה"
                text = ((f"{why}היא נגמרה {near[-1]['before_end']:.0f} שניות לפני העצירה.\n" if near else why)
                        + "הרכב יצא ב-U2? ללחוץ רווח ולסיים.\nלא בטוח? גם אז רווח. הווידאו יכריע.\n"
                        + ("בטוח שלא יצא? אפשר להמשיך." if go_on else "הזמן נגמר."))
            else:
                title = "ההארכה לא פעלה לפני העצירה"
                text = (f"{why}אם הייתה יציאה, היא לא בגלל ההארכה.\n"
                        + ("אפשר להמשיך לנסוע. לסיום: רווח." if go_on else "הזמן נגמר."))
            near = bool(near) or "log_error" in seg
            seg["near_stop"] = near
            try:
                if not self.wait(title, text, "Longer hold was on." if near else "Longer hold was not on.", self.lead):
                    self.trial["end"] = "no_enter"
                    break
            except Abort:
                self.trial["end"] = "ended_after_longer_hold" if near else "ended_by_operator"
                self.pump_quiet(1.0)
                break
            if not go_on:
                break
        self.trial_summary()

    def pump_quiet(self, dur: float) -> None:
        """Stand still for `dur` s and forget the keys pressed: one press must not also end the next screen."""
        end = time.perf_counter() + dur
        while time.perf_counter() < end:
            self._set(50.0, 0.0)
            self.ui.poll_abort()
            time.sleep(0.05)

    def trial_summary(self) -> None:
        segs = self.trial["segments"]
        holds = [h for s in segs for h in s["holds"]]
        back = sum(h["to"] == "pass" for h in holds)
        self.trial.update(longer_holds=len(holds), back_in_lane=back, ran_out_too=sum(h["to"] == "stop" for h in holds),
                          run_outs_without_it=sum(len(s["run_outs"]) for s in segs))
        if self.trial["end"] == "ended_after_longer_hold":
            title = "הנסיעה נעצרה אחרי הארכה"
        else:
            title = f"ההארכה פעלה {len(holds)} פעמים" if holds else "ההארכה לא פעלה: אין הכרעה"
        text = (f"חזר לנתיב אחרי הארכה: {back}\nנעצר למרות ההארכה: {self.trial['ran_out_too']}\n"
                f"עצירות ימינה בלי הארכה: {self.trial['run_outs_without_it']}\n"
                "את מעברי ה-U2 סופרים בווידאו.\nלעצור עכשיו את צילום הווידאו.")
        try:
            self.wait(title, text, "Trial over.", 1.0)
        except Abort:                                          # Space here only closes the summary: it must not also reach
            self.pump_quiet(1.0)                               # the next screen (2026-12-27: a full trial logged "aborted")

    def run(self, still_s: float = 15.0, lead: float = 25.0, stages: tuple[str, ...] = STAGES,
            lap_s: float = LAP_S) -> dict:
        t0 = time.perf_counter()
        self.lead = lead
        meta = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "straights": list(self.straights),
                "circles": list(self.circles), "straight_s": self.straight_s, "circle_s": self.drive_s,
                "aborted": False, "error": None}
        try:
            self.connect()
            if "board" in stages and self.wait(
                    "צילום המסלול בעמידה", "להניח את הרכב בתוך נתיב, בכיוון הנסיעה.\nהוא יעמוד ויצלם. לא לגעת בו.",
                    "Board. Put the car in its lane.", lead):
                self.ui.show("מצלם", f"במשך {still_s:.0f} שניות. לא לגעת ברכב.", "Recording.")
                scores: list[float] = []
                self.record("board", still_s, on_frame=lambda s: scores.append(s))
                self.noise = sorted(scores)[len(scores) // 2] if scores else 0.1
            if "start" in stages:
                self.start()
            if "straight" in stages:
                for v in self.straights:
                    self.straight(v)
            if "circles" in stages:
                for v in self.circles:
                    self.circle("left", v)
                    self.circle("right", v)
            if "trim" in stages:
                for k, units in enumerate(self.trims, 1):
                    self.trim(units, k)
            if "circles22" in stages:
                self.circle("left", 22.0)
                self.circle("right", 22.0)
            if "lap" in stages:
                for profile, self.pipe in self.laps:
                    self.lap(lap_s, f"lap_{profile}")
            if "u2trial" in stages:
                self.u2_trial(lap_s)
            self.ui.show("סיימנו. תודה!", "אפשר לכבות את הרכב ולהטעין.", "Done.")
            self.pump(2.0)
        except Abort:
            meta["aborted"] = True
            self.ui.show("נעצר", "נלחץ מקש העצירה", "Stopped.")
        except RuntimeError as e:
            meta["error"] = str(e)
            self.ui.show("אין תמונה מהרכב", "לא הייתה נסיעה. לבדוק שהרכב דלוק.", "Failed. No video.")
        finally:
            self.car.set_control(50.0, 0.0)
        meta.update(seconds=round(time.perf_counter() - t0, 1), noise=round(self.noise, 3),
                    start_onset=self.start_onset, stages=self.stages)
        if self.trial is not None:
            meta["trial"] = self.trial
        return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("car_ip", nargs="?", help="car IP (car_hop passes the gateway)")
    ap.add_argument("out", nargs="?", type=Path, help="run log JSON")
    ap.add_argument("--sim", action="store_true", help="dry run on the sim car")
    ap.add_argument("--car", default="new", help="which car, for the log (memory: note car + charge per drive)")
    ap.add_argument("--charge", default="full", help="battery state, for the log")
    ap.add_argument("--stages", default=",".join(STAGES), help="comma list, e.g. circles")
    ap.add_argument("--trims", default=",".join(map(str, TRIMS)), help="trim stage, CH1 units, e.g. --trims=-12,-16")
    ap.add_argument("--lap-s", type=float, default=LAP_S)
    ap.add_argument("--cap", type=float, default=LAP_CAP, help="speed cap of the lap, %%")
    ap.add_argument("--profile", default=LAP_PROFILE, help="config profile(s) of the lap, comma list: one lap stage each")
    ap.add_argument("--check", action="store_true", help="only build the lap's pipeline and exit (before the WiFi hop)")
    ap.add_argument("--wait-car", metavar="NAME", help="only tell the operator to switch the car on and wait until a WiFi "
                    "network that starts with NAME is in range (after --check, before the WiFi hop)")
    ap.add_argument("--lead", type=float, default=25.0, help="--no-ui only: seconds to wait instead of Enter")
    ap.add_argument("--no-ui", action="store_true", help="no window and no voice (dry run only)")
    a = ap.parse_args(argv)
    stages = tuple(x.strip() for x in a.stages.split(",") if x.strip())
    if not stages or set(stages) - set(STAGES + EXTRA):
        ap.error(f"--stages must be from {','.join(STAGES + EXTRA)}")
    if not 0 < a.cap <= MAX_CAP:           # before --check: a refused cap must not show up only on the car's WiFi
        ap.error(f"--cap must be in (0, {MAX_CAP:.0f}]")
    if "u2trial" in stages:                # the wrong profile would drive a whole block without the rule under test
        from app.control.profiles import load_profiles
        from app.vision.edge_track import EdgeTrackConfig
        known = load_profiles()[0]
        ext = {p: EdgeTrackConfig.from_yaml(known[p].config).hold_ext_s if p in known else 0.0 for p in a.profile.split(",")}
        if len(ext) != 1 or min(ext.values()) <= 0.0:
            ap.error(f"u2trial needs one profile with the longer hold (hold_ext_s > 0), got {ext}")
        print("longer hold, s:", ext)
    if a.check:
        print("profile ok:", *(make_pipe(p)[1] for p in a.profile.split(",")))
        return 0
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.wait_car:
        ui = BlockUI()
        try:
            return wait_car(ui, a.wait_car, a.lap_s if {"lap", "u2trial"} & set(stages) else 0.0)
        finally:
            ui.close()
    if not a.sim and not a.car_ip:
        ap.error("car_ip is required without --sim")
    if a.no_ui and not a.sim:
        ap.error("--no-ui leaves no stop key: only with --sim")
    laps = [(p, make_pipe(p)[0]) for p in a.profile.split(",")] if {"lap", "u2trial"} & set(stages) else []
    used = None
    if a.sim:
        car = SimLive()
    else:
        from app.real.config import RealCarConfig
        from app.real.real_car import RealCar
        cfg = RealCarConfig.from_yaml(car_ip=a.car_ip)
        used = {"car": cfg.car or "common", **vars(cfg.mapping)}
        print("car mapping:", used, flush=True)
        car = RealCar(cfg)
    out_dir = Path("races/newcar") / time.strftime("sim_%Y%m%d_%H%M%S" if a.sim else "%Y%m%d_%H%M%S")
    ui = None
    try:
        ui = BlockUI(not a.no_ui)
        block = NewCarBlock(car, ui, out_dir, trims=[int(x) for x in a.trims.split(",")], laps=laps, cap=a.cap)
        if a.sim:
            block.still_max = 8.0
        meta = block.run(lead=a.lead, stages=stages, lap_s=a.lap_s)
        meta.update(profiles=[p for p, _ in laps], mapping=used, car=a.car, charge=a.charge, stats=car.stats())
    finally:
        car.stop()
        if ui is not None:
            ui.close()
    out_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(meta, indent=1, ensure_ascii=False)
    for p in filter(None, (out_dir / "block.json", a.out)):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    print(text, f"\nbundles: {out_dir}", flush=True)
    return 1 if meta["error"] or meta["aborted"] else 0


if __name__ == "__main__":
    sys.exit(main())
