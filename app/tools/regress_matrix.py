"""Regression matrix (S15d): every candidate config on every set recording (+ the sim gate), one table per board.

Usage:
    python -m app.tools.regress_matrix app/control/config/tuned_real_comp_crawl_s14o2.yaml \
        app/control/config/tuned_real_comp_crawl_s14y2.yaml [--gate] [--reuse] [--save-best] \
        [--rec pink:races/web_race_2026xxxx_xxxxxx] [--out races/s15d]

Each recording is replayed with `app.tools.replay_race` (8 at a time) into `<out>/replay/<cand>_<id>/`;
the counts per recording are tier 0, hold, stop frames and holds longer than 12 frames (as
races/s14y2/tiers.py). `--gate` also runs the S14z sim gate (`benchmark --car real --mode full`, 6 tracks,
seed blocks 0 / 3 / 6, files `<out>/gate_<cand>_seed<s>.txt`, reused if present) and adds a "sim" board
(micro exits without x_friend, x_friend exits, laps).

Best so far: `<out>/best.json` holds, per recording, the best tier 0 / hold / stop seen and by which
candidate (`--save-best` merges this run's values into it). A candidate FAILS when on any recording its
tier 0 is below the best by more than `--tol` x frames, or hold / stop above the best by more than that;
in the sim, micro exits above the best at all, x_friend exits above the best + 1. Exit code 1 if any fails.
`--reuse` keeps a replay whose replay.csv is newer than both the config and the recording.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# board -> recordings (S15d set: S14y2 replays + the home board's other side)
RECORDINGS: dict[str, list[str]] = {
    "home": ["races/web_manual_20261207_225643", "races/web_manual_20261207_225805",
             "races/web_manual_20261208_175621", "races/web_manual_20261208_093559",
             "races/web_manual_20261208_095802"],
    "home_side2": ["races/web_manual_20261208_233935"],
    "clutter": ["races/web_manual_20261203_204940"],
    "friend_blue": ["races/web_race_20261208_094344", "races/web_race_20261208_231738"],
}
GATE_TRACKS = ("m_tight", "m_uturn", "m_hairpin", "m_chicane", "m_oval", "x_friend")
PREFIX = "tuned_real_comp_crawl_"


def cand_name(cfg: Path) -> str:
    s = cfg.stem
    return s[len(PREFIX):] if s.startswith(PREFIX) else s


def rec_id(rec: str) -> str:
    return rec.rstrip("/\\").rsplit("_", 1)[-1]


def counts(replay_csv: Path) -> dict:
    """tier 0 / hold / stop frames, holds > 12 frames, longest hold, of one replay.csv."""
    with open(replay_csv, newline="") as f:
        rows = list(csv.DictReader(f))
    t = collections.Counter(r["tier"] for r in rows)
    m = collections.Counter(r["mode"] for r in rows)
    run, eps = 0, []
    for r in rows:
        if r["mode"] == "hold":
            run += 1
        elif run:
            eps.append(run)
            run = 0
    if run:
        eps.append(run)
    return {"n": len(rows), "tier0": t["0"], "hold": m["hold"], "stop": m["stop"],
            "holds12": sum(e > 12 for e in eps), "longest": max(eps, default=0)}


def replay(cfg: Path, rec: str, out: Path, reuse: bool, py: str) -> dict:
    d = out / "replay" / f"{cand_name(cfg)}_{rec_id(rec)}"
    csv_p = d / "replay.csv"
    src = Path(rec) / "original.mp4"
    fresh = (csv_p.exists() and csv_p.stat().st_mtime > cfg.stat().st_mtime
             and (not src.exists() or csv_p.stat().st_mtime > src.stat().st_mtime))
    if not (reuse and fresh):
        d.mkdir(parents=True, exist_ok=True)
        with open(d.with_suffix(".log"), "w") as log:
            subprocess.run([py, "-m", "app.tools.replay_race", rec, "--config", str(cfg), "--out", str(d)],
                           stdout=log, stderr=subprocess.STDOUT, check=True)
    return counts(csv_p)


def parse_gate(files: list[Path]) -> dict | None:
    """micro exits (without x_friend), x_friend exits, laps over the seed-block files; None if one is missing."""
    micro = xf = laps = 0
    for f in files:
        if not f.exists():
            return None
        for line in f.read_text().splitlines():
            p = line.split()
            if len(p) >= 6 and p[0] == "full" and p[1].startswith(("m_", "x_")):
                ex, lp = int(p[3]), int(p[4])
                laps += lp
                if p[1] == "x_friend":
                    xf += ex
                else:
                    micro += ex
    return {"micro": micro, "x_friend": xf, "laps": laps}


def gate(cfg: Path, out: Path, py: str) -> dict | None:
    files = [out / f"gate_{cand_name(cfg)}_seed{s}.txt" for s in (0, 3, 6)]
    for s, f in zip((0, 3, 6), files):
        if not f.exists():
            with open(f, "w") as fh:
                subprocess.run([py, "-m", "app.training.benchmark", "--car", "real", "--mode", "full",
                                "--tracks", *GATE_TRACKS, "--seeds", "3", "--seed0", str(s), "--duration", "30",
                                "--workers", "8", "--config", str(cfg)], stdout=fh, stderr=subprocess.STDOUT)
    return parse_gate(files)


def merge_best(best: dict, results: dict[str, dict[str, dict]], gates: dict[str, dict | None]) -> dict:
    """best[rec] = {"tier0": [value, cand], "hold": [...], "stop": [...]}; best["sim"] likewise (lower exits)."""
    out = json.loads(json.dumps(best))
    for cand, per in results.items():
        for rec, c in per.items():
            b = out.setdefault(rec, {})
            for k, better in (("tier0", max), ("hold", min), ("stop", min)):
                if k not in b or better(c[k], b[k][0]) != b[k][0]:
                    b[k] = [c[k], cand]
    for cand, g in gates.items():
        if g is None:
            continue
        b = out.setdefault("sim", {})
        for k, better in (("micro", min), ("x_friend", min), ("laps", max)):
            if k not in b or better(g[k], b[k][0]) != b[k][0]:
                b[k] = [g[k], cand]
    return out


def failures(per: dict[str, dict], g: dict | None, best: dict, tol: float) -> list[str]:
    """Why one candidate is worse than the best beyond the tolerance (empty = pass)."""
    why = []
    for rec, c in per.items():
        b = best.get(rec)
        if not b:
            continue
        slack = tol * c["n"]
        if c["tier0"] < b["tier0"][0] - slack:
            why.append(f"{rec_id(rec)} tier0 {c['tier0']} < best {b['tier0'][0]} ({b['tier0'][1]})")
        for k in ("hold", "stop"):
            if c[k] > b[k][0] + slack:
                why.append(f"{rec_id(rec)} {k} {c[k]} > best {b[k][0]} ({b[k][1]})")
    if g is not None and "sim" in best:
        b = best["sim"]
        if g["micro"] > b["micro"][0]:
            why.append(f"sim micro exits {g['micro']} > best {b['micro'][0]} ({b['micro'][1]})")
        if g["x_friend"] > b["x_friend"][0] + 1:
            why.append(f"sim x_friend exits {g['x_friend']} > best {b['x_friend'][0]} + 1 ({b['x_friend'][1]})")
    return why


def table(boards: dict[str, list[str]], cands: list[str], results: dict, gates: dict, best: dict) -> str:
    lines = []
    w = max(10, *(len(c) for c in cands))
    for board, recs in boards.items():
        lines.append(f"\n## {board}   (tier0 / hold / stop / holds>12)")
        lines.append(f"{'rec':>8} " + " ".join(f"{c:>{w + 12}}" for c in cands) + "   best tier0 / hold / stop")
        for rec in recs:
            cells = []
            for c in cands:
                r = results[c].get(rec)
                cells.append(f"{r['tier0']:>5}/{r['hold']:>4}/{r['stop']:>4}/{r['holds12']:>2}".rjust(w + 12)
                             if r else "-".rjust(w + 12))
            b = best.get(rec, {})
            bs = " / ".join(f"{b[k][0]} ({b[k][1]})" for k in ("tier0", "hold", "stop") if k in b)
            lines.append(f"{rec_id(rec):>8} " + " ".join(cells) + f"   {bs}")
    if any(g is not None for g in gates.values()):
        lines.append("\n## sim gate   (micro exits / x_friend exits / laps, seeds 0-8)")
        for c in cands:
            g = gates.get(c)
            lines.append(f"{c:>{w}}: " + (f"{g['micro']} / {g['x_friend']} / {g['laps']}" if g else "-"))
        b = best.get("sim", {})
        lines.append(f"{'best':>{w}}: " + " / ".join(f"{b[k][0]} ({b[k][1]})" for k in ("micro", "x_friend", "laps")
                                                       if k in b))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("configs", nargs="+", type=Path)
    ap.add_argument("--rec", action="append", default=[], help="extra recording, board:path (e.g. pink:races/...)")
    ap.add_argument("--only", default="", help="comma list of boards to run (default all)")
    ap.add_argument("--out", type=Path, default=Path("races/s15d"))
    ap.add_argument("--gate", action="store_true", help="also run / read the sim gate")
    ap.add_argument("--reuse", action="store_true")
    ap.add_argument("--save-best", action="store_true")
    ap.add_argument("--tol", type=float, default=0.02, help="tolerance as a share of the recording's frames")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    boards = {k: list(v) for k, v in RECORDINGS.items()}
    for spec in a.rec:
        board, _, path = spec.partition(":")
        boards.setdefault(board, []).append(path)
    if a.only:
        keep = set(a.only.split(","))
        boards = {k: v for k, v in boards.items() if k in keep}
    a.out.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    cands = [cand_name(c) for c in a.configs]
    jobs = [(c, r) for c in a.configs for recs in boards.values() for r in recs]
    with ThreadPoolExecutor(a.workers) as ex:
        done = list(ex.map(lambda j: replay(j[0], j[1], a.out, a.reuse, py), jobs))
    results: dict[str, dict[str, dict]] = {c: {} for c in cands}
    for (cfg, rec), c in zip(jobs, done):
        results[cand_name(cfg)][rec] = c
    gates = {cand_name(c): gate(c, a.out, py) for c in a.configs} if a.gate else {}
    best_p = a.out / "best.json"
    stored = json.loads(best_p.read_text()) if best_p.exists() else {}
    best = merge_best(stored, results, gates)
    print(table(boards, cands, results, gates, best))
    bad = 0
    print()
    for c in cands:
        why = failures(results[c], gates.get(c), best, a.tol)
        bad += bool(why)
        print(f"{c}: {'FAIL: ' + '; '.join(why) if why else 'pass'}")
    if a.save_best:
        best_p.write_text(json.dumps(best, indent=1))
        print(f"best so far -> {best_p}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
