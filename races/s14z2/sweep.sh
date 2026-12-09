#!/bin/bash
# S14z2 sweep: candidate variants (races/s14z2/cands/*.yaml) on 3 home + 2 friend recordings.
PY=.venv/Scripts/python.exe
RUNS="web_manual_20261207_225643 web_manual_20261208_164301 web_manual_20261208_175621 web_race_20261208_231738 web_manual_20261208_231913"
for c in races/s14z2/cands/*.yaml; do n=$(basename $c .yaml)
  for r in $RUNS; do id=${r#web_*_}
    $PY -m app.tools.replay_race races/$r --config $c --out races/s14z2/rep/${n}_$id > races/s14z2/rep/${n}_$id.log 2>&1 &
    while [ $(jobs -r | wc -l) -ge 7 ]; do sleep 2; done
  done
done
wait; echo done
