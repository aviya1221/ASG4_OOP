#!/bin/sh
# S14y2: replay the lighting / colour set with each candidate in races/s14y2/cands/<name>.yaml
# usage: sh races/s14y2/replay_all.sh base h30 ...   (outputs races/s14y2/<cand>_<rec>/)
PY=.venv/Scripts/python.exe
for c in "$@"; do
  for r in web_manual_20261207_225643 web_manual_20261207_225805 web_manual_20261208_093559 web_manual_20261208_095802 \
           web_manual_20261208_175621 web_manual_20261203_204940 web_race_20261208_094344 web_race_20261208_231738 \
           web_manual_20261208_233935; do
    id=${r##*_}
    $PY -m app.tools.replay_race races/$r --config races/s14y2/cands/$c.yaml --out races/s14y2/${c}_$id > races/s14y2/${c}_$id.log 2>&1 &
  done
  wait
done
