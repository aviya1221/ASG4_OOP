#!/bin/bash
# S14z2: replay every recording with _s14o2 (base) and _s14z2 (candidate). Run from the repo root.
PY=.venv/Scripts/python.exe
RUNS="web_manual_20261207_225643 web_manual_20261207_225805 web_manual_20261208_152920 web_manual_20261208_164301
web_manual_20261208_175621 web_manual_20261208_233935 web_race_20261208_231738 web_manual_20261208_231913
web_manual_20261208_231411 web_manual_20261208_093559 web_manual_20261208_095802 web_manual_20261203_204940"
for cfg in ${CFGS:-s14o2 s14z2}; do
  for r in $RUNS; do
    id=${r##*_}; id=${r#web_*_}
    $PY -m app.tools.replay_race races/$r --check --config app/control/config/tuned_real_comp_crawl_$cfg.yaml \
      --out races/s14z2/rep/${cfg}_$id > races/s14z2/rep/${cfg}_$id.log 2>&1 &
    while [ $(jobs -r | wc -l) -ge 7 ]; do sleep 2; done
  done
done
wait
echo done
