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
The trim stage counts from the middle of the mapping in use.
The screen says in Hebrew what to do and what is being checked; nothing goes on until Enter. Space / Esc = stop now (ends the block).
Bundles in races/newcar/<time>/<stage>/; offline: `python -m app.tools.newcar_report races/newcar/<time>`.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from app.telemetry.recorder import RaceRecorder
from app.tools.pink_block import MAX_CAP, Block, BlockUI, SimLive, make_pipe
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
EXTRA = ("trim", "circles22", "lap")    # blocks 2 and 3
BLOCK2 = ("trim", "circles22")
LAP_S, LAP_CAP, LAP_PROFILE = 60.0, 30.0, "s14y10"
FILM = "הטלפון מצלם וידאו מלמעלה, כל הלוח בתמונה."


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
    ap.add_argument("--lead", type=float, default=25.0, help="--no-ui only: seconds to wait instead of Enter")
    ap.add_argument("--no-ui", action="store_true", help="no window and no voice (dry run only)")
    a = ap.parse_args(argv)
    stages = tuple(x.strip() for x in a.stages.split(",") if x.strip())
    if not stages or set(stages) - set(STAGES + EXTRA):
        ap.error(f"--stages must be from {','.join(STAGES + EXTRA)}")
    if not 0 < a.cap <= MAX_CAP:           # before --check: a refused cap must not show up only on the car's WiFi
        ap.error(f"--cap must be in (0, {MAX_CAP:.0f}]")
    if a.check:
        print("profile ok:", *(make_pipe(p)[1] for p in a.profile.split(",")))
        return 0
    if not a.sim and not a.car_ip:
        ap.error("car_ip is required without --sim")
    if a.no_ui and not a.sim:
        ap.error("--no-ui leaves no stop key: only with --sim")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    laps = [(p, make_pipe(p)[0]) for p in a.profile.split(",")] if "lap" in stages else []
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
