#!/bin/sh
# usage: sweep.sh <name> <config> <runs...>  -> races/s14o2/<name>_<run>/replay.csv
cd "$(dirname "$0")/../.."
n=$1; c=$2; shift 2
for r in "$@"; do
  .venv/Scripts/python.exe -m app.tools.replay_race races/web_manual_$r --config "$c" --out races/s14o2/${n}_$r > races/s14o2/${n}_$r.log 2>&1 &
done
wait
