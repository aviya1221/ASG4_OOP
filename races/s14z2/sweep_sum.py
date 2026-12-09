"""S14z2: tier 0 / hold frames / holds / stop / jumps per variant on the sweep recordings (base = s14o2)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from score import counts, load  # noqa: E402
D = Path(__file__).parent / "rep"
IDS = ["20261207_225643", "20261208_164301", "20261208_175621", "20261208_231738", "20261208_231913"]
for v in ["s14o2", "s14z2", "g15", "a15", "g15a15"]:
    print(v.ljust(7), " | ".join(f"{i[-6:]} " + "/".join(str(x) for x in counts(load(D / f"{v}_{i}" / "replay.csv")))
                               for i in IDS if (D / f"{v}_{i}" / "replay.csv").exists()))
