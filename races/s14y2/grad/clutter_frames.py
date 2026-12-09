"""S14y2: per-frame tiers on the 204940 off-board / object frames for several detector override sets.
usage: python races/s14y2/grad/clutter_frames.py "k=v k=v" "k=v ..." ..."""
import json, sys
from dataclasses import replace
from pathlib import Path
import yaml
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from app.tools.eval_paper import run_clip
from app.vision.lane_detector import DetectorConfig
lab = json.load(open("data/frames_board/labels.json"))
fr = sorted(set(lab["offboard"]["204940"]["frames"]) | set(lab["objects"]["204940"]["none"]))
print("frames", fr)
for arg in sys.argv[1:]:
    ov = {k: yaml.safe_load(v) for k, v in (s.split("=", 1) for s in arg.split())}
    t = run_clip(replace(DetectorConfig.from_yaml(), **ov), Path("races/web_manual_20261203_204940/original.mp4"))["tiers"]
    print(" ".join(f"{f}:{t[f]}" for f in fr), "|", {k: v for k, v in ov.items() if k.startswith("guard_lat")})
