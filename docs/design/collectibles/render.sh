#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
src="$PWD"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"
ffmpeg -loglevel error -i "$src/game.png" -vf crop=444:634:546:170 -pix_fmt rgb24 -f rawvideo front
ffmpeg -loglevel error -i "$src/game.png" -vf crop=440:632:1066:130 -pix_fmt rgb24 -f rawvideo back
g++ -std=c++17 -O3 -fopenmp "$src/render.cpp" -o render
OMP_NUM_THREADS=4 ./render | ffmpeg -loglevel error -f rawvideo -pixel_format rgb24 -video_size 1080x1920 -framerate 30 -i - -vcodec libx264 -threads 4 -preset veryfast -crf 16 -pix_fmt yuv420p -movflags +faststart McDavid-Card.mp4
mv McDavid-Card.mp4 "$src/"
