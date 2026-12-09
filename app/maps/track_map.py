"""Top-down track map (card S13m): `tracks/<name>.yaml` + `tracks/<name>.png`, one per track we drove.

Format (all lengths in metres, top-down world frame, x right, y up):
- the centre line as a closed polyline, `points: [[x, y, half_w], ...]`, samples `ds_m` apart (0.01 m), in the
  driving direction; s = 0 is the first point (the start line); `half_w` = centre line to edge line (one lane);
- summary numbers: length, road width (2 x half_w) median / min / max, tightest centre-line radius and where;
- `png`: the top-down picture (road, edge lines, dashed centre, red start line, arrow = driving direction,
  a tick every 0.5 m of s) with its scale and origin, so a viewer can place s on it.
The map library is the folder (`--maps-dir`, default `tracks/` at the repo root); `list_maps` lists it
for the web page's picker (S15b part B). Sim tracks are exported into the same format (`app.tools.build_map`),
so a sim run and a real run draw the same mini-map.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import cv2
import numpy as np
import yaml

from app.sim import track_gen
from app.sim.track_gen import Track

MAPS_DIR = Path(__file__).resolve().parents[2] / "tracks"
DS = track_gen.DS
RADIUS_SMOOTH_M = 0.05      # curvature is averaged over this much s before the tightest radius is read


def resample_closed(xy: np.ndarray, ds: float = DS, w: np.ndarray | None = None):
    """Closed polyline -> samples `ds` apart along its arc length (first point kept). `w` (per point) is
    interpolated along. Returns xy (and w when given)."""
    xy = np.asarray(xy, float)
    closed = np.vstack([xy, xy[:1]])
    seg = np.hypot(*np.diff(closed, axis=0).T)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    n = max(8, int(round(s[-1] / ds)))
    q = np.arange(n) * (s[-1] / n)
    out = np.column_stack([np.interp(q, s, closed[:, 0]), np.interp(q, s, closed[:, 1])])
    if w is None:
        return out
    wc = np.concatenate([np.asarray(w, float), [float(w[0])]])
    return out, np.interp(q, s, wc)


@dataclass
class TrackMap:
    name: str
    xy: np.ndarray                    # (N, 2) centre line, DS apart, driving direction, xy[0] = start line
    half_w: np.ndarray                # (N,) centre line to edge line
    source: str = ""                  # where the geometry came from (photo / trace / sim catalogue)
    notes: dict = field(default_factory=dict)
    px_per_m: float = 400.0           # PNG scale
    margin_m: float = 0.06

    @classmethod
    def from_track(cls, t: Track, source: str = "", **kw) -> "TrackMap":
        return cls(t.id, np.asarray(t.xy, float).copy(), np.asarray(t.w_s, float).copy(),
                   source or f"sim catalogue app.sim.track_gen.get_track('{t.id}')", **kw)

    @classmethod
    def from_points(cls, name: str, xy: np.ndarray, half_w, source: str = "", **kw) -> "TrackMap":
        """Any closed centre line (a trace, clicked points): resampled to DS; `half_w` scalar or per point."""
        xy = np.asarray(xy, float)
        w = np.full(len(xy), float(half_w)) if np.ndim(half_w) == 0 else np.asarray(half_w, float)
        xy, w = resample_closed(xy, DS, w)
        return cls(name, xy, w, source, **kw)

    # ---------------- geometry ----------------
    @cached_property
    def track(self) -> Track:
        """The same centre line as a sim `Track` (heading, curvature, `project`)."""
        return track_gen.from_points(self.name, self.xy, float(np.median(self.half_w)), lane_w_s=self.half_w)

    @property
    def n(self) -> int:
        return len(self.xy)

    @property
    def length(self) -> float:
        return self.track.length

    def kappa_smooth(self, span_m: float = RADIUS_SMOOTH_M) -> np.ndarray:
        k = max(1, int(round(span_m / DS)))
        ker = np.ones(k) / k
        kap = self.track.kappa
        pad = np.concatenate([kap[-k:], kap, kap[:k]])
        return np.convolve(pad, ker, mode="same")[k:-k]

    def tightest(self) -> tuple[float, float]:
        """(tightest centre-line radius m, its s m) from the smoothed curvature."""
        ks = np.abs(self.kappa_smooth())
        i = int(np.argmax(ks))
        return (float(1.0 / ks[i]) if ks[i] > 0 else float("inf")), float(i * DS)

    def pose_at(self, s: float) -> tuple[float, float, float]:
        return self.track.pose_at(s)

    def project(self, p, hint: int | None = None) -> tuple[int, float, float]:
        """Nearest centre-line sample -> (index, s m, lateral m, + = right)."""
        return self.track.project(np.asarray(p, float), hint)

    def wrap_ds(self, s_new: float, s_old: float) -> float:
        """Signed shortest step from s_old to s_new along the closed line."""
        L = self.length
        return (s_new - s_old + L / 2) % L - L / 2

    # ---------------- picture ----------------
    @property
    def bounds(self) -> tuple[float, float, float, float]:
        t = self.track
        pts = np.vstack([t.left_edge, t.right_edge])
        m = self.margin_m
        return (float(pts[:, 0].min() - m), float(pts[:, 1].min() - m),
                float(pts[:, 0].max() + m), float(pts[:, 1].max() + m))

    def to_px(self, p, px_per_m: float | None = None, origin=None) -> np.ndarray:
        """World metres -> PNG pixels (y down). `origin` = (x_min, y_max) of the picture."""
        k = px_per_m or self.px_per_m
        x0, _, _, y1 = self.bounds if origin is None else (origin[0], 0, 0, origin[1])
        p = np.asarray(p, float)
        return np.stack([(p[..., 0] - x0) * k, (y1 - p[..., 1]) * k], axis=-1)

    def render(self, px_per_m: float | None = None, ticks_m: float = 0.5, small: bool = False) -> np.ndarray:
        """Top-down BGR picture of the map. `small`: road + start line only (the overlay mini-map)."""
        k = px_per_m or self.px_per_m
        x0, y0, x1, y1 = self.bounds
        w, h = int(np.ceil((x1 - x0) * k)), int(np.ceil((y1 - y0) * k))
        img = np.full((h, w, 3), (60, 60, 60) if small else (205, 210, 214), np.uint8)
        t = self.track
        P = lambda a: self.to_px(a, k).round().astype(np.int32)
        c = P(t.xy)
        road = (225, 225, 225) if small else (245, 245, 245)
        for i in range(t.n):                       # road: one thick segment per sample (width varies along s)
            j = (i + 1) % t.n
            cv2.line(img, tuple(c[i]), tuple(c[j]), road, max(1, int(round(2 * t.w_s[i] * k))), cv2.LINE_AA)
        if not small:
            ink = (40, 40, 40)
            cv2.polylines(img, [P(t.left_edge)], True, ink, max(1, int(k * 0.004)), cv2.LINE_AA)
            cv2.polylines(img, [P(t.right_edge)], True, ink, max(1, int(k * 0.004)), cv2.LINE_AA)
            step = max(1, int(0.02 / DS))
            for i in range(0, t.n, 2 * step):       # dashed centre line
                cv2.line(img, tuple(c[i]), tuple(c[min(i + step, t.n - 1)]), (120, 120, 120), 1, cv2.LINE_AA)
            n_tick = int(ticks_m / DS)
            for i in range(n_tick, t.n, n_tick):
                cv2.circle(img, tuple(c[i]), max(2, int(k * 0.006)), (200, 120, 0), -1, cv2.LINE_AA)
                cv2.putText(img, f"{i * DS:.1f}", tuple(c[i] + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 120, 0), 1,
                            cv2.LINE_AA)
        a, b = P(t.left_edge[0]), P(t.right_edge[0])       # start line, red
        cv2.line(img, tuple(a), tuple(b), (0, 0, 220), max(2, int(k * 0.006)), cv2.LINE_AA)
        if not small:
            i_arrow = min(t.n - 1, int(0.12 / DS))
            cv2.arrowedLine(img, tuple(c[0]), tuple(c[i_arrow]), (0, 0, 220), 2, cv2.LINE_AA, tipLength=0.3)
        return img

    # ---------------- files ----------------
    def save(self, maps_dir: Path | str = MAPS_DIR) -> tuple[Path, Path]:
        d = Path(maps_dir)
        d.mkdir(parents=True, exist_ok=True)
        png = d / f"{self.name}.png"
        cv2.imwrite(str(png), self.render())
        r_min, s_r = self.tightest()
        road = 2 * self.half_w
        x0, _, _, y1 = self.bounds
        doc = {
            "name": self.name,
            "format": "S13m track map v1",
            "source": self.source,
            "created": time.strftime("%Y-%m-%d"),
            "units": "m; world frame x right, y up (top-down)",
            "start": "s = 0 at points[0] (start line); driving direction = point order",
            "ds_m": DS,
            "length_m": round(self.length, 3),
            "road_width_m": {"median": round(float(np.median(road)), 4), "min": round(float(road.min()), 4),
                             "max": round(float(road.max()), 4)},
            "tightest_radius_m": round(r_min, 4),
            "tightest_at_s_m": round(s_r, 2),
            "radius_smoothing_m": RADIUS_SMOOTH_M,
            **({"notes": self.notes} if self.notes else {}),
            "png": {"file": png.name, "px_per_m": self.px_per_m, "origin_m": [round(x0, 4), round(y1, 4)],
                    "origin_is": "top-left pixel corner = (x_min, y_max)"},
            "points": [[round(float(x), 4), round(float(y), 4), round(float(w), 4)]
                       for (x, y), w in zip(self.xy, self.half_w)],
        }
        y = d / f"{self.name}.yaml"
        y.write_text(yaml.safe_dump(doc, sort_keys=False, default_flow_style=None, width=120), encoding="utf-8")
        return y, png

    @classmethod
    def load(cls, name_or_path: str | Path, maps_dir: Path | str = MAPS_DIR) -> "TrackMap":
        p = Path(name_or_path)
        if p.suffix != ".yaml":
            p = Path(maps_dir) / f"{name_or_path}.yaml"
        doc = yaml.safe_load(p.read_text(encoding="utf-8"))
        a = np.asarray(doc["points"], float)
        return cls(doc["name"], a[:, :2], a[:, 2], doc.get("source", ""), doc.get("notes", {}) or {},
                   px_per_m=float(doc.get("png", {}).get("px_per_m", 400.0)))


def list_maps(maps_dir: Path | str = MAPS_DIR) -> list[dict]:
    """The map library: one entry per `<name>.yaml` (name, length, road width, tightest radius, png)."""
    out = []
    for p in sorted(Path(maps_dir).glob("*.yaml")):
        try:
            doc = yaml.safe_load(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001  a broken file must not hide the others
            continue
        if not isinstance(doc, dict) or "points" not in doc:
            continue
        out.append({"name": doc["name"], "length_m": doc.get("length_m"),
                    "road_width_m": (doc.get("road_width_m") or {}).get("median"),
                    "tightest_radius_m": doc.get("tightest_radius_m"),
                    "png": (doc.get("png") or {}).get("file"), "source": doc.get("source", "")})
    return out
