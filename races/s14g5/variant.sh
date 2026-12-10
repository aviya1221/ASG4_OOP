#!/bin/sh
# S14g5 parameter variant: races/s14g5/variant.sh NAME "key: val" ["key: val" ...] -> replays of 233935 / 225643 / 235216
# into races/s14g5/rep/NAME_<id>, then cmp against _s14g3.
n=$1; shift
cfg=races/s14g5/v_$n.yaml
cp app/control/config/tuned_real_comp_crawl_s14g5.yaml $cfg
for kv in "$@"; do echo "  $kv" >> $cfg; done
for r in web_manual_20261208_233935 web_manual_20261207_225643 web_manual_20261209_235216; do
  .venv/Scripts/python.exe -m app.tools.replay_race races/$r --config $cfg --out races/s14g5/rep/${n}_${r##*_} > /dev/null 2>&1 &
done; wait
REP=races/s14g5/rep CAND=$n .venv/Scripts/python.exe races/s14g5/cmp.py 233935 225643 235216
