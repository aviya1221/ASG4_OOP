#!/bin/sh
# usage: gate.sh <name> <config>  -> races/s14o2/gate_<name>_seed{0,3,6}.txt
cd "$(dirname "$0")/../.."
for s in 0 3 6; do
  .venv/Scripts/python.exe -m app.training.benchmark --car real --mode full --tracks m_tight m_uturn m_hairpin m_chicane m_oval x_friend --seeds 3 --seed0 $s --duration 30 --workers 8 --config "$2" > races/s14o2/gate_$1_seed$s.txt 2>&1
done
