#!/bin/bash
# Cold route: one process per game, each loads the pack again.
OUT=$1; SEED=$2; shift 2
RT=/root/runs/week-12/inputs/v1-complete-portable-runtime
PACK=/root/runs/week-11/inputs/models/portable-models-2026-11-21-pr51/v1.5-ind-hou-overtime.slcpack
mkdir -p $OUT; cd $RT; i=0; : > $OUT/timings.txt
for pair in "$@"; do
  game=${pair%%=*}; snap=${pair#*=}; s=$(date +%s)
  PYTHONNOUSERSITE=1 /root/envs/lp-py312/bin/python simulate_portable_pack.py --model v1.5 --game $game --snapshot $snap --pack $PACK --pack-sha256 727820b921ce79e4bcb3e168a3586cca16513715da87d3380e95a298cd7a17c8 --games 1 --seed-start $SEED --with-player-lines --out $OUT/$(printf %02d $i)_$game.json > $OUT/$(printf %02d $i)_$game.log 2>&1
  echo "$i $game rc=$? wall=$(( $(date +%s) - s ))" >> $OUT/timings.txt; i=$((i+1))
done
echo DONE >> $OUT/timings.txt
