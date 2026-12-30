# Home, December 30 order: app captures (desktop agent)

Branch `feat/home-dec30-mobile-web` (micahp/legendarypicks). The app's Home is `mobile/NativeHome.js`
with `mobile/HomeEdition/Feed.js` and the logic in `mobile/homeFeed.cjs`. Mockups:
`docs/design/homepage/LP-Home-Mobile.png` (three scroll positions) and `LP-Home-Scroll.png`.

The app reads **production** (`https://legendarypicks.xyz/api`). Everything this Home uses is already
served there: `/home/edition`, `/home/live`, `/news/editorial`, `/sports/picks/me`, `/sports/crowd`,
`/collectibles/me`. Production ignores the new `leagues` parameter until the backend change on this
branch is released; the app keeps the fan's leagues itself meanwhile.

Wait until the RedZone stream is not live before starting the emulator.

## Steps

1. `git fetch origin feat/home-dec30-mobile-web` and check it out in the app checkout you use for
   captures. In `mobile/`, run `node --test tests/*.test.cjs` and keep the summary.
2. Start the app the usual way (Expo, iPhone simulator or Android emulator, about 390 pt wide).
3. Open Home and capture, dark theme then light theme (Profile → theme):
   - the top: live strip (only while a game is live) and Featured Props with its controls and the
     Last 5/10/20 chart;
   - Top Stories and For You (with the All pill and any Houston / Texas / Longhorns style pills from
     the device's places, if set);
   - Upcoming, with the Who wins? names;
   - Completed Games (after the first finals tonight);
   - Around the Leagues;
   - one full-page scroll (stitched or a screen recording) to set beside `LP-Home-Scroll.png`.
4. Tonight while games are live (NBA and NHL from about 6 PM CT, Miami–Utah at 6:30 PM CT) capture
   the live strip and For You again, and after the first finals capture Completed Games: score row,
   publisher clip link (it opens the publisher's page, no Play button), recap, Box score and Game
   community, and the Your pick line if the device has a pick on that game.
5. Tap a winner on an upcoming game and capture the saved line; open a Top Stories row and an Around
   the Leagues row and confirm they open the outlet.

Show the images to Micah before pushing them to any public `proof/` branch. Return the test summary,
the captures, and anything that did not match the mockups.
