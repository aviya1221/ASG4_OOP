# S14i work in progress (checkpoint 2026-12-06)

Done: image stats (image_stats.json), RenderEffects.micro() (commit 8b00a68), gap run pd_comp_real
(`--config tuned_real_comp.yaml`, hash 291e436791 = S14b, bypass bit-identical).

Gap (p10 / exits / clean / speed), bypass -> full:
- m_holdout 13.32/0/40/0.253 -> 14.00/0/40/0.268 (+5.1 %; S14b +5.0 %)
- m_tight   11.50/8/36/0.249 -> 0.55/181/7/0.257 (-95.2 %; S14b 0.50/322/0)
- x_friend   1.80/245/0/0.245 -> 1.78/259/2/0.168 (-1.1 %; S14b -61.7 %)

m_tight ablation, cars 100-104, 30 s, full (exits / p10): micro 17/0.74, no exposure 10/0.52,
no pitch 12/0.53, no gain 7/0.53, no blur+gamma 17/0.50, only exposure 14/0.72, all off 7/0.57
(S14b: S8 effects 22, all off 3). 5 cars: +-5 exits is noise; even with all effects off the first
bend fails -> the m_tight collapse is mostly NOT image effects.

TODO: render_check result (render_check.json), pytest + golden, report §10, ROADMAP Handoff + tick, commit + push.
