"""S14y2: accepted (tier 0-2) frames inside the 204940 off-board stretches (dense, every frame) per override set.
usage: python races/s14y2/grad/clutter_dense.py "k=v ..." ..."""
import sys
from dataclasses import replace
from pathlib import Path
import yaml
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from app.tools.eval_paper import run_clip
from app.vision.lane_detector import DetectorConfig
SPANS = [(445, 530), (895, 1080), (1920, 1955), (2420, 2530)]
for arg in sys.argv[1:]:
    ov = {k: yaml.safe_load(v) for k, v in (s.split("=", 1) for s in arg.split())}
    t = run_clip(replace(DetectorConfig.from_yaml(), **ov), Path("races/web_manual_20261203_204940/original.mp4"))["tiers"]
    acc = [int(sum(0 <= t[f] <= 2 for f in range(a, b + 1))) for a, b in SPANS]
    print("accepted per span", acc, "total", sum(acc), "of", sum(b - a + 1 for a, b in SPANS), "|",
          {k: v for k, v in ov.items() if k.startswith("guard_lat")})
