"""Build the S13m map library: `tracks/<name>.yaml` + PNG per track (format: app/maps/track_map.py).

  python -m app.tools.build_map --all                       # every track we drove + the sim catalogue
  python -m app.tools.build_map --sim x_home m_oval         # chosen sim / traced tracks
  python -m app.tools.build_map --csv my.csv --name race_mat # a new trace (x_m, y_m, lane_w_m per row)

Real boards come from a photo / phone video through `app.tools.trace_track` (homography of the board to a
metric top-down view, dashes chained into the centre line, CSV as in app/sim/tracks/); this tool turns that
CSV (or a sim track) into a map. The home board (`x_home`, 70 x 100 cm) and the friend's track (`x_friend`)
are such traces (S14e / S14r). Start line = the CSV's first point, direction = point order.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from app.maps.track_map import MAPS_DIR, TrackMap
from app.sim import track_gen

DRIVEN = {"x_home": "home board 70 x 100 cm (S14r trace of races/s14q4_phone_a.mp4, the board the S13b / S13r "
                    "recordings were driven on); start line on the left straight, counter-clockwise",
          "x_pink": "lecturer's pink board 70 x 100 cm (S14y8 trace of races/boards/pink_track_top_1.jpg, dashes and "
                    "edge lines as drawn); start line on the left straight, direction B = clockwise",
          "x_friend": "friend's track (S14e trace of the photo races/1000398482.jpg, coloured lines; lane "
                      "scaled to 0.05 m, top-left corner bridged)"}
SIM = ("video", "oval", "s_bend", "chicane", "m_oval", "m_tight", "m_uturn", "m_hairpin", "m_chicane")


def from_sim(track_id: str) -> TrackMap:
    micro = track_gen.is_micro(track_id)
    t = track_gen.get_track(track_id, lane_w=track_gen.MICRO_LANE_W if micro else track_gen.LANE_W)
    src = DRIVEN.get(track_id, "")
    note = {"driven": track_id in DRIVEN, "sim_track": track_id}
    return TrackMap.from_track(t, source=src, notes=note, px_per_m=400.0 if micro else 40.0,
                               margin_m=0.06 if micro else 0.6)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="the driven tracks (x_home, x_friend) + the sim catalogue")
    ap.add_argument("--sim", nargs="*", default=[], help="sim / traced track ids (app.sim.track_gen)")
    ap.add_argument("--csv", type=Path, help="a traced centre line: x_m, y_m, lane_w_m per row (2 header rows)")
    ap.add_argument("--name", help="map name for --csv")
    ap.add_argument("--source", default="", help="free text: where the --csv came from")
    ap.add_argument("--maps-dir", type=Path, default=MAPS_DIR)
    a = ap.parse_args()
    maps = [from_sim(i) for i in ((*DRIVEN, *SIM) if a.all else ()) + tuple(a.sim)]
    if a.csv:
        arr = np.loadtxt(a.csv, delimiter=",", comments="#", skiprows=2)
        maps.append(TrackMap.from_points(a.name or a.csv.stem, arr[:, :2], arr[:, 2], source=a.source or str(a.csv)))
    if not maps:
        ap.error("nothing to build: --all, --sim or --csv")
    for m in maps:
        y, _ = m.save(a.maps_dir)
        r, s = m.tightest()
        w = 2 * m.half_w
        print(f"{m.name:10s} length {m.length:6.2f} m  road {np.median(w) * 100:5.1f} cm "
              f"({w.min() * 100:.1f}-{w.max() * 100:.1f})  tightest R {r * 100:5.1f} cm at s {s:.2f} m  -> {y}")


if __name__ == "__main__":
    main()
