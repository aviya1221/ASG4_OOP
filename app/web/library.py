"""Race library (S15c): tags, notes, per-file download, logs-only zip, phone video link, `best` git tag.

Reads and writes only the bundle folders `races/web_*` (their `tags.json`), lists the phone videos
`races/*.mp4` and makes / pushes local `best-run-*` git tags. Nothing here touches the drive session's
frame or control path; heavy work (zips, video files, git) is refused while the car drives (`busy()`).

`tags.json` (in the bundle folder, next to summary.json; travels with the folder):
    {"tags": ["best", "exit"], "note": "free text", "phone": {"file": "20261208_175635.mp4", "offset_s": -14}}
`offset_s`: phone t = rec t + offset_s (the cards write "phone t = rec t - 14" -> -14).

`best` <-> git: tagging `best` makes an annotated local tag `best-run-YYYYMMDD-HHMM` (bundle time; message
names the bundle) on the commit that was HEAD at the bundle time, if no `best-run-*` tag names the bundle
yet. A `best-run-*` tag whose message names a bundle shows `best` on it. Pushing a tag is separate
(`push_tag`, the page asks first) and never automatic.
"""
from __future__ import annotations

import io
import json
import re
import struct
import subprocess
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Callable

TAG_RE = re.compile(r"^[a-z0-9][a-z0-9_.\-]{0,31}$")
BUNDLE_RE = re.compile(r"web_[a-z]+_(\d{8})_(\d{6})(?:_\d+)?")
PHONE_TIME_RE = re.compile(r"(\d{8})_(\d{6})")
BEST_TAG_RE = re.compile(r"^best-run-\d{8}-\d{4}(?:-\d+)?$")
LOG_SUFFIXES = (".csv", ".json", ".txt", ".log", ".yaml")
NOTE_MAX = 500
CODEC_STRINGS = {"avc1": 'video/mp4; codecs="avc1.42E01E"', "avc3": 'video/mp4; codecs="avc1.42E01E"',
                 "hvc1": 'video/mp4; codecs="hvc1.1.6.L93.B0"', "hev1": 'video/mp4; codecs="hev1.1.6.L93.B0"',
                 "mp4v": 'video/mp4; codecs="mp4v.20.8"', "av01": 'video/mp4; codecs="av01.0.04M.08"'}


class LibraryError(ValueError):
    """A request the library refuses (bad name, bad tag, busy); `status` = HTTP code for the page."""

    def __init__(self, msg: str, status: int = 400):
        super().__init__(msg)
        self.status = status


def bundle_time(name: str) -> datetime | None:
    m = BUNDLE_RE.fullmatch(name)
    return datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S") if m else None


def mp4_codec(path: Path) -> str | None:
    """Fourcc of the first video sample entry (moov/trak/mdia/minf/stbl/stsd), e.g. 'avc1' or 'mp4v'; None
    when the file is not a readable MP4. Reads only box headers and the stsd box."""
    try:
        with open(path, "rb") as f:
            return _find_stsd(f, 0, path.stat().st_size, ("moov", "trak", "mdia", "minf", "stbl", "stsd"))
    except (OSError, struct.error):
        return None


def _find_stsd(f, start: int, end: int, chain: tuple[str, ...]) -> str | None:
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        size, kind = struct.unpack(">I4s", f.read(8))
        hdr = 8
        if size == 1:
            size, hdr = struct.unpack(">Q", f.read(8))[0], 16
        elif size == 0:
            size = end - pos
        if size < hdr:
            return None
        kind = kind.decode("latin-1")
        if kind == chain[0]:
            if len(chain) == 1:                         # stsd: version/flags(4) count(4) entry: size(4) fourcc
                f.seek(pos + hdr + 8 + 4)
                return f.read(4).decode("latin-1")
            found = _find_stsd(f, pos + hdr, pos + size, chain[1:])
            if found is not None and (kind != "trak" or found in CODEC_STRINGS):
                return found                             # trak: skip audio tracks (mp4a)
        pos += size
    return None


class Library:
    def __init__(self, races_dir: Path, busy: Callable[[], str] = lambda: "", git_dir: Path | None = None):
        """`busy()`: a non-empty reason while the car drives (race / manual / recording): zips, video files
        and git are refused then. `git_dir`: where git runs (default: the races folder, inside the repo)."""
        self.root = Path(races_dir)
        self.busy = busy
        self.git_dir = Path(git_dir) if git_dir else self.root

    # ---------------- guards ----------------
    def bundle_dir(self, name: str) -> Path:
        """The bundle folder `name`: a `web_*` folder directly inside the races folder, else 404."""
        if not name or "/" in name or "\\" in name or name in (".", ".."):
            raise LibraryError("no such bundle", 404)
        d = (self.root / name).resolve()
        if d.parent != self.root.resolve() or not d.name.startswith("web_") or not d.is_dir():
            raise LibraryError("no such bundle", 404)
        return d

    def bundle_file(self, name: str, fname: str) -> Path:
        """A file directly inside bundle `name` (no '..', no folders, no absolute paths), else 404."""
        d = self.bundle_dir(name)
        if not fname or "/" in fname or "\\" in fname or fname.startswith(".") or ":" in fname:
            raise LibraryError("no such file", 404)
        p = (d / fname).resolve()
        if p.parent != d or not p.is_file():
            raise LibraryError("no such file", 404)
        if p.suffix.lower() == ".mp4":
            self._not_busy()
        return p

    def phone_file(self, fname: str) -> Path:
        """A phone video `races/<fname>.mp4` (directly in the races folder), else 404."""
        if not fname or "/" in fname or "\\" in fname or ":" in fname or not fname.lower().endswith(".mp4"):
            raise LibraryError("no such phone video", 404)
        p = (self.root / fname).resolve()
        if p.parent != self.root.resolve() or not p.is_file():
            raise LibraryError("no such phone video", 404)
        return p

    def _not_busy(self) -> None:
        reason = self.busy()
        if reason:
            raise LibraryError(f"{reason}: videos, zips and git wait until Stop", 409)

    # ---------------- listing ----------------
    def meta(self, name: str) -> dict:
        p = self.bundle_dir(name) / "tags.json"
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            m = {}
        return {"tags": [t for t in m.get("tags", []) if isinstance(t, str)],
                "note": str(m.get("note", "") or ""), "phone": m.get("phone") or None}

    def list(self) -> dict:
        best = self.best_tags()
        out, used = [], {}
        def when(p: Path) -> str:                       # newest first, races and manual drives mixed
            t = bundle_time(p.name)
            return t.isoformat() if t else datetime.fromtimestamp(p.stat().st_mtime).isoformat()
        for d in sorted(self.root.glob("web_*"), key=lambda p: (when(p), p.name), reverse=True):
            if not d.is_dir() or not (d / "summary.json").exists():
                continue
            m = self.meta(d.name)
            git_tag = best.get(d.name)
            tags = list(m["tags"]) + (["best"] if git_tag and "best" not in m["tags"] else [])
            for t in tags:
                used[t] = used.get(t, 0) + 1
            try:
                s = json.loads((d / "summary.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                s = {}
            files = []
            for p in sorted(d.iterdir()):
                if p.is_file():
                    f = {"name": p.name, "size": p.stat().st_size}
                    if p.suffix.lower() == ".mp4":
                        f["codec"] = mp4_codec(p)
                    files.append(f)
            bt = bundle_time(d.name)
            out.append({"id": d.name, "time": bt.isoformat() if bt else None, "files": files,
                        "tags": tags, "note": m["note"], "phone": m["phone"], "git_tag": git_tag,
                        "duration_s": s.get("duration_s"), "frames": s.get("frames"),
                        "source": s.get("source"), "profile": s.get("profile")})
        return {"bundles": out, "tags": sorted(used, key=lambda t: (-used[t], t)),
                "codecs": CODEC_STRINGS}

    def phone_videos(self, name: str | None = None) -> list[dict]:
        """`races/*.mp4`, closest in time to bundle `name` first (time from the file name, else mtime)."""
        t0 = bundle_time(name) if name else None
        vids = []
        for p in self.root.glob("*.mp4"):
            if not p.is_file():
                continue
            m = PHONE_TIME_RE.search(p.name)
            try:
                t = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S") if m else None
            except ValueError:
                t = None
            t = t or datetime.fromtimestamp(p.stat().st_mtime)
            vids.append({"file": p.name, "time": t.isoformat(), "size": p.stat().st_size,
                         "dt_s": round(abs((t - t0).total_seconds())) if t0 else None})
        key = (lambda v: (v["dt_s"], v["file"])) if t0 else (lambda v: v["time"])
        return sorted(vids, key=key, reverse=t0 is None)

    # ---------------- downloads ----------------
    def logs_zip(self, name: str) -> bytes:
        """The bundle's logs (csv / json / txt / log / yaml, no video) as one small zip, in memory."""
        d = self.bundle_dir(name)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(d.iterdir()):
                if p.is_file() and p.suffix.lower() in LOG_SUFFIXES:
                    zf.write(p, f"{d.name}/{p.name}")
        return buf.getvalue()

    def check_free(self) -> None:
        self._not_busy()

    # ---------------- edits ----------------
    def update(self, name: str, tags: list | None = None, note: str | None = None,
               phone: dict | None | bool = False) -> dict:
        """Set the bundle's tags / note / phone link (None for `phone` = detach; False = unchanged). Adding
        `best` makes the local git tag; removing `best` while a git tag names the bundle is refused.
        Returns {"bundle": entry fields, "message": ...}."""
        d = self.bundle_dir(name)
        m = self.meta(name)
        msg = []
        if tags is not None:
            clean = []
            for t in tags:
                t = str(t).strip().lower()
                if not TAG_RE.match(t):
                    raise LibraryError(f"bad tag {t!r}: a-z 0-9 _ . - (max 32)")
                if t not in clean:
                    clean.append(t)
            best = self.best_tags()
            if "best" not in clean and best.get(name):
                raise LibraryError(f"best comes from git tag {best[name]}; delete it first "
                                   f"(git tag -d {best[name]}) to untag", 409)
            if "best" in clean and not best.get(name):
                self._not_busy()
                msg.append(f"git tag {self.make_best_tag(name, m['note'] if note is None else note)} created (local)")
            m["tags"] = clean
        if note is not None:
            m["note"] = str(note)[:NOTE_MAX]
        if phone is None:
            m["phone"] = None
        elif phone is not False:
            f = self.phone_file(str(phone.get("file", ""))).name
            try:
                off = float(phone.get("offset_s", 0))
            except (TypeError, ValueError):
                raise LibraryError("offset_s must be a number") from None
            if not -3600 <= off <= 3600:
                raise LibraryError("offset_s out of range")
            m["phone"] = {"file": f, "offset_s": off}
        tmp = d / "tags.json.tmp"
        tmp.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(d / "tags.json")
        return {"ok": True, "id": name, **m, "message": "; ".join(msg)}

    # ---------------- git ----------------
    def _git(self, *args: str, check: bool = True) -> str:
        r = subprocess.run(["git", *args], cwd=self.git_dir, capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        if check and r.returncode != 0:
            raise LibraryError(f"git {args[0]}: {(r.stderr or r.stdout).strip()}", 500)
        return r.stdout

    def best_tags(self) -> dict[str, str]:
        """{bundle id: best-run-* tag} from the tag messages (the first bundle id each message names)."""
        try:
            out = self._git("for-each-ref", "refs/tags/best-run-*",
                            "--format=%(refname:short)%1f%(contents)%1e", check=False)
        except (OSError, subprocess.SubprocessError):
            return {}
        found = {}
        for rec in out.split("\x1e"):
            if "\x1f" not in rec:
                continue
            tag, body = rec.strip().split("\x1f", 1)
            m = BUNDLE_RE.search(body)
            if m and m.group(0) not in found:
                found[m.group(0)] = tag
        return found

    def make_best_tag(self, name: str, note: str = "") -> str:
        """Annotated local tag best-run-YYYYMMDD-HHMM on the commit that was HEAD at the bundle time."""
        t = bundle_time(name)
        if t is None:
            raise LibraryError(f"no time in bundle name {name}")
        base = tag = f"best-run-{t:%Y%m%d-%H%M}"
        n = 2
        while self._git("tag", "-l", tag).strip():
            tag, n = f"{base}-{n}", n + 1
        commit = self._git("rev-list", "-1", f"--before={t:%Y-%m-%d %H:%M:%S}", "HEAD").strip() or "HEAD"
        msg = f"Best run: recording races/{name}" + (f" - {note.strip()}" if note.strip() else "")
        self._git("tag", "-a", tag, "-m", msg, commit)
        return tag

    def push_tag(self, tag: str, remote: str = "origin") -> str:
        """Push one best-run-* tag (the page confirms first)."""
        if not BEST_TAG_RE.match(tag) or not self._git("tag", "-l", tag).strip():
            raise LibraryError(f"no local tag {tag}", 404)
        self._not_busy()
        self._git("push", remote, f"refs/tags/{tag}")
        return f"pushed {tag} to {remote}"
