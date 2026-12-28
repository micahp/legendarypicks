# The Nightcap

Standalone Legendary Picks homepage prototype for the December 27, 2026 NFL slate. Open index.html in a browser or serve this folder through a static development server. No build, login or API key is required.

Start one video to play through the available highlights. Nightcap starts with the featured plays across games. Selecting a score limits playback to that game. The player revisits skipped clips, skips failed sources and stops when the queue is complete. The pick is illustrative and the quiz saves its answer in the browser.

## Snapshot and limits

The four runtime files match the private Sites source at commit 277e32449bdbf1cb91d7f55b6dcbbf5ebfa7cfac. The earlier slideshow's unused archive images and hosting configuration are omitted.

- data.js contains nine saved recaps and legacy photo metadata.
- clips.js contains 52 ESPN clip references and their original availability windows. The videos and thumbnails remain on the publisher's servers. The windows end December 29–30, 2026 UTC. After expiry the page falls back to written recaps.
- app.js handles selection, playback, the sample pick and the quiz. index.html contains the layout and styles.

This is an isolated design reference outside the application routes. Keep the [ESPN page-link policy](../../backend/espn_clips.py) in place. For an app integration, use authorized players and current media availability under the [game highlights specification](../../docs/specifications/GAME-HIGHLIGHTS.md). The static references here do not grant reuse rights.
