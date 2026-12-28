#!/bin/sh
# One process per arm, $1 arms at a time. Arms share no output folder.
cd "$(dirname "$0")"
mkdir -p logs out
printf '%s\n' old-main-split current-main-split current-main-unified-fixed current-main-unified-pass current-main-unified-both dev-unified |
  xargs -P "${1:-2}" -I{} sh -c '/root/envs/lp-py312/bin/python -I -u runner_arms.py --arm {} >> logs/{}.log 2>&1; echo "{} exit $?" >> logs/finished.log'
echo ALL-DONE >> logs/finished.log
