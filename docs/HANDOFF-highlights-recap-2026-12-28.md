# Server handoff • Jaguars at Cowboys highlights and recap photography

Run this now on the completed December 27, 2026 game, Jacksonville 30–24 Dallas, LP event 401873154. Use feat/nfl-game-highlights at 5a1b803eecc2f698faf676744670d1acfe4f8a8a or its handoff commit. Work in an isolated worktree on the server. Read AGENTS.md, CLAUDE.md, docs/specifications/GAME-HIGHLIGHTS.md and docs/RUNBOOK-parallel-dev-servers-and-hmr.md first. Keep dev, production and existing timers unchanged. No scheduling, new ESPN calls, paid X API or image-generation spend.

## 1. Verify playback on the real game page

Use the current site stack and stored game data. Check /game/nfl/401873154#highlights on the authorized development origin with desktop and mobile viewports. Trace pages/game/[league]/[gameId].tsx, components/Game/Highlights.tsx, components/Game/XHighlights.tsx and pages/watch.tsx. The eight X links on this branch are hand-selected. Previous tests used a local final-score fixture. Verify the actual LP game loads before claiming end-to-end success.

Test official YouTube players for the following individual highlights first. Include a direct watch link on failure. The publication delays are relative to the recorded play wall clock, not discovery or playback measurements.

| Official NFL upload | Play CT | Posted CT | Delay |
|---|---|---|---|
| [Tuten opening TD](https://www.youtube.com/watch?v=luKJnmtCskI) | 7:33:27 pm | 7:40:24 pm | 6:57 |
| [Pickens four-yard TD](https://www.youtube.com/watch?v=fQNkD952T0o) | 8:27:48 pm | 8:37:25 pm | 9:37 |
| [Pickens contested TD](https://www.youtube.com/watch?v=7UM1qQvDuxE) | 8:50:58 pm | 8:59:21 pm | 8:23 |

Also inspect the [NFL recap](https://www.youtube.com/watch?v=NedkF2zVDsE), [Jaguars recap](https://www.youtube.com/watch?v=TpudIeJO-lQ) and [Lawrence highlights](https://www.youtube.com/watch?v=n8lSxLPJGLU). Confirm game and play visually. The first three clips and Jaguars recap reported playableInEmbed but the actual YouTube player showed an NFL display restriction locally. Test only supported embeds, with the correct origin. No circumventing restrictions or rehosting.

Compare the [Abdullah X post](https://x.com/NFL/status/2137398701606006959) with [Yahoo's game blog](https://sports.yahoo.com/nfl/live/jaguars-cowboys-score-live-updates-highlights-stats-week-16-sunday-night-football-235623148.html). Both use twitter-tweet markup, data-dnt and platform.twitter.com/widgets.js. Locally widgets.js returned 200 and cdn.syndication.twimg.com/tweet-result returned 403. Do not infer a server result from that.

Capture a click on the actual game page, two advancing player timestamps and changing frames of the intended play. Exclude ads. Return short screen evidence if permitted, otherwise logs and exact errors. Distinguish direct watch, embed load and playback. If blocked, keep the source link available and continue the photo review separately.

## 2. Choose a recap hero using real plays

Review the actual footage through permitted sources. Look for Abdullah’s go-ahead TD and celebration, Montaric Brown’s second INT, Tuten breaking free and Pickens high-pointing the ball. The first two suit a Jacksonville win. Pickens may be the strongest action image for a Dallas-focused story. The initial thumbnail review found two Dallas catches, a wide Tuten shot and a Jacksonville reaction. These are previews only. Check the frame against the headline.

Start with a manual comparison. For sources authorized for frame capture, make a private contact sheet of 6–10 distinct shots with player, action, source URL, timestamp, credit and reuse status. Compare against the existing LP photo and a rights-cleared still. Prefer sharp faces, ball visibility, emotion, separation and clear lower-left space. Discard duplicate angles, blur, obstructed players and score graphics that interfere with copy. Preserve required attribution and marks. No new pipeline until the candidates beat the baseline.

Treat viewing, embedding, extracting and republishing as separate permissions. Check [YouTube terms](https://www.youtube.com/static?template=terms) and [NFL Films licensing](https://www.nflfilms.com/licensing/footage_licensing). If still rights are missing, provide a timecoded shot list instead of copying frames and use a licensed editorial image or LP-owned fallback for the rendered page. Do not publish any asset or commit footage.

## 3. Return visuals

Follow Micah’s Penguins–Hurricanes reference. Dark, open layout, score strip at top, roughly 1.85:1 hero on the left at two-thirds width, bottom-left white recap headline over a lower gradient, featured prop on the right, four highlight thumbnails below and tabs underneath. Keep separators minimal. Use actual Jaguars–Cowboys data. Show the selected image in the postgame article and game detail at 1440px and 390px. Return the contact sheet or timecode shortlist, choice and rationale, rights status, playback evidence, failures, cost and any code changes with exact commit. Keep the test private.
