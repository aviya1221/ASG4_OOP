"""Named config profiles (S15d): `app/control/config/profiles.yaml` -> {name: Profile}."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

INDEX = Path(__file__).parent / "config" / "profiles.yaml"
ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Profile:
    name: str
    config: Path
    boards: tuple[str, ...] = ()
    chosen: str = ""
    numbers: str = ""
    extra: dict = field(default_factory=dict, compare=False)

    def summary(self) -> dict:
        return {"name": self.name, "config": self.config.as_posix(), "boards": list(self.boards),
                "chosen": self.chosen, "numbers": self.numbers}


def load_profiles(index: Path | None = None) -> tuple[dict[str, Profile], str]:
    """(profiles by name, default name). Relative config paths are relative to the repo root; a missing
    config file is an error, so a typo shows at start-up, not when the profile is picked on race day."""
    index = index or INDEX
    d = yaml.safe_load(Path(index).read_text()) or {}
    out: dict[str, Profile] = {}
    for name, p in (d.get("profiles") or {}).items():
        cfg = Path(p["config"])
        if not cfg.is_absolute():
            cfg = ROOT / cfg
        if not cfg.exists():
            raise FileNotFoundError(f"profile {name}: {cfg}")
        out[name] = Profile(name, cfg, tuple(p.get("boards") or ()), str(p.get("chosen", "")),
                            str(p.get("numbers", "")).strip(),
                            {k: v for k, v in p.items() if k not in ("config", "boards", "chosen", "numbers")})
    default = d.get("default") or next(iter(out), "")
    if out and default not in out:
        raise KeyError(f"default profile {default!r} not in {index}")
    return out, default
