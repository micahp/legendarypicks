# Week 13 player movement replays

This folder contains the first saved inside-zone run from each of the 13 accepted Week 13 games. Each JSON file contains the regenerated 30 Hz player trajectories and event timeline for all 22 players. The overview page overlays the runner, first contacting defender and the most recent blocker recorded against that defender.

Open `index.html` in a browser for the overview. Select a replay link to inspect all player frames and timestamped events in the JSON.

`manifest.json` records the source game and ratings hashes, engine revision, replay result digest check, frame count, first tackle-contact time and file hashes. Every regenerated replay matched the original result digest.

The [passing play index](passing.md) lists verified targets. Open `passing.html` locally for animated player and ball movement.
