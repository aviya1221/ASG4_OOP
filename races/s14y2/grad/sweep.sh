#!/bin/sh
# S14y2 gradient sweep: 093559 replay + 204940 / 213331 clutter per candidate in races/s14y2/grad/cands/<c>.yaml
D=races/s14y2/grad; PY=.venv/Scripts/python.exe
run(){ c=$1; $PY -m app.tools.replay_race races/web_manual_20261208_093559 --config $D/cands/$c.yaml --out $D/${c}_093559 > $D/${c}_093559.log 2>&1
 set -- $(sed -n '/^detector:/,$p' $D/cands/$c.yaml | grep -v '^detector:' | sed 's/^ *//; s/: /=/')
 $PY -m app.tools.eval_paper --board --clip 204940 213331 --set "$@" > $D/eval_$c.txt 2>&1; }
for c in "$@"; do run $c & done; wait
for c in "$@"; do $PY $D/summ.py $c; done
