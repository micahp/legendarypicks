#!/bin/bash
P=/root/runs/week-12/p0p4-profile-2026-11-30
PACK=/root/runs/week-11/inputs/models/portable-models-2026-11-21-pr51/v1.5-ind-hou-overtime.slcpack
SNAP=/root/runs/week-11/snapshots/rerun-2026-11-22/2026_11_IND_HOU.json
RT=/root/runs/week-12/inputs/v1-complete-portable-runtime/simulate_portable_pack.py
mkdir -p $P/cprofile
cd $(dirname $RT)
start=$(date +%s.%N)
PYTHONNOUSERSITE=1 /root/envs/lp-py312/bin/python -m cProfile -o $P/cprofile/run.prof $RT --model v1.5 --game 2026_11_IND_HOU --snapshot $SNAP --pack $PACK --pack-sha256 727820b921ce79e4bcb3e168a3586cca16513715da87d3380e95a298cd7a17c8 --games 1 --seed-start 300001 --out $P/cprofile/results.json --records-out $P/cprofile/records.jsonl > $P/cprofile/stdout.log 2> $P/cprofile/stderr.log
rc=$?
end=$(date +%s.%N)
echo "rc=$rc wall=$(echo "$end - $start" | bc)" > $P/cprofile/status.txt
