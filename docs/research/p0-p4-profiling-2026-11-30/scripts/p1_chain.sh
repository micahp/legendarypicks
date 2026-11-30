#!/bin/bash
P1=/root/runs/week-12/p0p4-profile-2026-11-30/p1
cd $P1
PYTHONNOUSERSITE=1 /root/envs/lp-py312/bin/python driver_p1.py $P1/overlay 300001 2026_11_IND_HOU=/root/runs/week-11/snapshots/rerun-2026-11-22/2026_11_IND_HOU.json 2026_11_ARI_KC=/root/runs/week-11/snapshots/2026_11_ARI_KC.portable.json 2026_11_IND_HOU=/root/runs/week-11/snapshots/rerun-2026-11-22/2026_11_IND_HOU.json > $P1/overlay.log 2>&1
echo "overlay rc=$?" > $P1/overlay.status
sh $P1/cold.sh $P1/cold 300001 2026_11_IND_HOU=/root/runs/week-11/snapshots/rerun-2026-11-22/2026_11_IND_HOU.json 2026_11_ARI_KC=/root/runs/week-11/snapshots/2026_11_ARI_KC.portable.json 2026_11_IND_HOU=/root/runs/week-11/snapshots/rerun-2026-11-22/2026_11_IND_HOU.json
