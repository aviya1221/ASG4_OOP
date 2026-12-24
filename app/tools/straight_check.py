"""Does the car pull to one side? Open-loop straight runs, wheel at 50 (the car's own trim), no camera steering.

    .\\app\\tools\\car_probe\\car_hop.ps1 -Module app.tools.straight_check -Out straight_check.json -ProbeArgs '--charge full'

On a straight line, each speed is driven there and back: a pull to the same side of the CAR both ways is the car
(trim / mechanics), a pull to the same side of the ROOM is the floor. Enter starts the first run; then the runs go on
by themselves, with `--gap-s` s to turn the car round by hand; each starts only once the car stands still. Space
during a run ends only that run; Space between runs ends the block. Bundles: races/newcar/<time>/straight<speed>_<n>_<way>/;
the camera's own drift: `python -m app.tools.newcar_report races/newcar/<time>`.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from app.tools.newcar_block import MAX_SPEED, NewCarBlock
from app.tools.pink_block import BlockUI, SimLive
from app.training.sysid import Abort

SPEEDS, RUN_S = (20.0, 23.0, 26.0), 7.0      # the race drives of 2026-12-24 ran at 20-23 % most of the time, 28 % at most
WAYS = ("there", "back")
GAP_S = 4.0                                  # s between runs to turn the car round by hand


class StraightCheck(NewCarBlock):
    def __init__(self, car, ui, out_dir: Path, speeds=SPEEDS, run_s: float = RUN_S, trims=(0,), gap_s: float = GAP_S):
        super().__init__(car, ui, out_dir, straights=[v for _ in trims for v in speeds for _ in WAYS], straight_s=run_s)
        if not all(-20 <= u <= 20 for u in trims):
            raise ValueError("trims must be in -20..20 CH1 units")
        self.units = [u for u in trims for _ in speeds for _ in WAYS]      # per run, added to the car's own trim, - = left
        self.k, self.gap_s = 0, float(gap_s)

    def _go(self, name: str, title: str) -> bool:
        """Enter before the first run only. Then `gap_s` to turn the car round; it starts once its picture is still
        (hands off). Still moving after 8 s more: ask for Enter, as in the other blocks."""
        if self.k > 1:
            end = time.perf_counter() + self.gap_s
            while (left := end - time.perf_counter()) > 0:
                self.ui.show(f"לסובב את הרכב: {left:.0f}", title + "\nלהניח על הקו, בכיוון ההפוך, ולהתרחק.",
                             "Turn the car." if left > self.gap_s - 0.3 else None)
                self.pump(min(0.5, left))
            self.ui.show("ידיים הצידה, הרכב מתחיל לנסוע", title, "Hands off.", car=True)
            if self.settle():
                return True
        return self.ready(name, title, f"להניח את הרכב על הקו, מכוון לאורכו, ולהתרחק.\nהוא ייסע {self.straight_s:.0f} שניות בלי לתקן הגה.\n"
                          f"אחר כך הנסיעות רצות לבד: {self.gap_s:.0f} שניות לסובב את הרכב.", f"Run {self.k}.", self.lead)

    def straight(self, v: float) -> None:
        from app.real.config import RealCarConfig
        way, u, m = WAYS[self.k % 2], self.units[self.k], RealCarConfig.from_yaml().mapping
        wheel = 50.0 + u * 50.0 / (m.steer_left_max if u < 0 else m.steer_right_max)
        self.k += 1
        name, n = f"straight{v:.0f}_{self.k}_{way}", len(self.straights)
        title = (f"נסיעה {self.k} מתוך {n}: {v:.0f}%" + (f", תיקון {abs(u)} {'שמאלה' if u < 0 else 'ימינה'}" if u else ""))
        if not self._go(name, title):
            return
        self.ui.show("הרכב נוסע ישר", "לא לגעת. רווח = עצירת הנסיעה הזאת.", car=True)
        try:
            res = self.record(name, self.straight_s, wheel, v)
        except Abort:                                          # record() has already stopped the car and closed the bundle
            res = "stopped_by_key"
            self.stages[-1]["result"] = res
        self.stages[-1]["trim"] = u
        self.ui.show("הרכב נעצר", "הווידאו נקטע" if res == "video_lost" else "", "Stopped.")
        end = time.perf_counter() + 0.5
        while time.perf_counter() < end:                       # the same key press must not also end the block
            self._set(50.0, 0.0)
            self.ui.poll_abort()
            time.sleep(0.05)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("car_ip", nargs="?", help="car IP (car_hop passes the gateway)")
    ap.add_argument("out", nargs="?", type=Path, help="run log JSON")
    ap.add_argument("--sim", action="store_true", help="dry run on the sim car, no window")
    ap.add_argument("--speeds", default=",".join(f"{v:.0f}" for v in SPEEDS), help=f"%%, comma list, up to {MAX_SPEED:.0f}")
    ap.add_argument("--run-s", type=float, default=RUN_S)
    ap.add_argument("--trims", default="0", help="CH1 units added to the car's trim, one set of runs each, e.g. --trims=-6,-11")
    ap.add_argument("--gap-s", type=float, default=GAP_S, help="seconds between runs to turn the car round")
    ap.add_argument("--charge", default="full", help="battery state, for the log")
    a = ap.parse_args(argv)
    if not a.sim and not a.car_ip:
        ap.error("car_ip is required without --sim")
    if a.gap_s < 2:
        ap.error("--gap-s must be at least 2")
    if not 0 < a.run_s <= 10:
        ap.error("--run-s must be in (0, 10]")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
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
        ui = BlockUI(not a.sim)
        block = StraightCheck(car, ui, out_dir, [float(v) for v in a.speeds.split(",")], a.run_s,
                              [int(x) for x in a.trims.split(",")], a.gap_s)
        if a.sim:
            block.still_max = 8.0
        meta = block.run(lead=0.2 if a.sim else 25.0, stages=("straight",))
        meta.update(kind="straight_check", mapping=used, car=used["car"] if used else "sim", charge=a.charge, stats=car.stats())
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
