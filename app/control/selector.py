"""Controller selector (stage 3b): Pure Pursuit on BEV, or PD in image space.

`mode="pd"` always drives the image-space PD (the Gate 2a controller).
`mode="pp"` drives Pure Pursuit while the BEV geometry is trusted and falls
back to PD otherwise. Trust is an exponential average of the per-frame BEV
sanity check (bev.sanity_check) over the frames where it can be tested (two
or more lines seen); frames with fewer lines leave it unchanged. Hysteresis
(drop below `trust_off`, regain above `trust_on`) stops flip-flopping. With no
BEV state at all (nothing detected yet) it uses PD, which stops the car.
On a switch the newly active controller is reset, so PD's derivative term
does not see a jump from a stale error.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.control.pd_image import Command, PDImageController
from app.control.pure_pursuit import PurePursuit
from app.vision.bev import Sanity
from app.vision.lane_state import LaneState


@dataclass(frozen=True)
class SelectorConfig:
    mode: str = "pd"          # "pd" | "pp"
    trust_alpha: float = 0.2  # weight of each tested frame
    trust_off: float = 0.5    # PP -> PD below this
    trust_on: float = 0.7     # PD -> PP above this
    trust_init: float = 1.0   # the nominal camera is trusted until the check says otherwise


@dataclass(frozen=True)
class Selection:
    cmd: Command
    active: str               # "pp" | "pd"
    trust: float


class ControllerSelector:
    def __init__(self, pd: PDImageController, pp: PurePursuit | None = None,
                 cfg: SelectorConfig | None = None):
        self.cfg = cfg or SelectorConfig()
        if self.cfg.mode not in ("pd", "pp"):
            raise ValueError(f"unknown controller mode {self.cfg.mode!r}")
        if self.cfg.mode == "pp" and pp is None:
            raise ValueError("mode 'pp' needs a PurePursuit controller")
        self.pd, self.pp = pd, pp
        self.reset()

    def reset(self) -> None:
        self.trust = self.cfg.trust_init
        self.use_pp = self.cfg.mode == "pp"
        self.active = "pd"

    def update_trust(self, sanity: Sanity | None) -> None:
        if sanity is None or sanity.ok is None:
            return
        c = self.cfg
        self.trust += c.trust_alpha * (float(sanity.ok) - self.trust)
        if self.use_pp and self.trust < c.trust_off:
            self.use_pp = False
        elif not self.use_pp and self.trust > c.trust_on:
            self.use_pp = True

    def step(self, image_state: LaneState | None, bev_state: LaneState | None,
             sanity: Sanity | None, t: float) -> Selection:
        if self.cfg.mode == "pd":
            return Selection(self.pd.step(image_state, t), "pd", self.trust)
        self.update_trust(sanity)
        want = "pp" if self.use_pp and bev_state is not None else "pd"
        if want != self.active:
            (self.pp if want == "pp" else self.pd).reset()
            self.active = want
        cmd = self.pp.step(bev_state, t) if want == "pp" else self.pd.step(image_state, t)
        return Selection(cmd, want, self.trust)
