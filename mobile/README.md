# Legendary Picks mobile — Phase 1 pilot

Expo opens native onboarding and a device-local feed. SQLite stores guest choices. Account sync is unavailable. The Houston collection uses dated team and school sources. LP player IDs 29436 and 10093 resolve Allen and Hills. Only Allen has a connected performance row. Scores, game details, profiles and research use the deployed LP site.

## Run on a device

Use Node 22.13+ and npm in mobile/.

```sh
cd mobile
npm ci
npm run check:deps
npm test
npx expo start --tunnel ngrok
```

Scan the QR code with a compatible Expo Go installation (SDK 58), or use
`npm run ios` / `npm run android` with the appropriate local simulator.
Do not alter root dependencies. Existing LP dev servers must remain untouched.

## Internal builds

The EAS preview profile is for internal iOS distribution / Android APK only.
The bundle ID and package name xyz.legendarypicks.mobile are provisional.
Before sending anything to EAS, inspect its build archive; exclude repository
backend datasets, local credentials, keys, and unrelated files. Use a clean,
standalone copy of the mobile directory if necessary. Set up the correct Expo
account/project, credentials and iOS test devices explicitly; do not submit to
either store. No EAS project or credentials are provisioned here.

```sh
npx eas-cli@latest login
npx eas-cli@latest build:configure
npx eas-cli@latest build --platform android --profile preview
npx eas-cli@latest build --platform ios --profile preview
```

An Apple Developer account and registered devices are needed for ad hoc iOS
distribution. The existing 512px web icon is reused for this preview; verify
generated assets and supply store-quality artwork before submission.

## Acceptance checks (not yet run on native devices)

- Compare the exact deployed website against the wrapper on iOS and Android.
  Open Home, Scores, Props, Leagues, News, Esports, Predict, Brackets, search,
  a game, a player, and all existing UFC optimizer/leaderboard and fantasy
  entry points that actually exist in that deployment. Record each URL and
  observable result; distinguish missing web features from wrapper failures.
- Check relative API requests, loading/empty/live/final states, keyboard,
  390px layout, safe areas, larger text, scroll, rotation, back/forward
  (including Next client-side routes), refresh and foreground/relaunch.
- Check external news links, same-origin popups, embedded video/audio and
  fullscreen playback. Subframe callbacks vary by platform; verify real media.
  External top-level HTTP(S) links open the system browser; other schemes are
  deliberately blocked. No arbitrary JS message bridge or native permissions.
- Check loss of connectivity, HTTP 4xx/5xx, retry and renderer termination.
  Retry remounts the WebView on error and can lose page-local state/history.
  Verify cookies, site storage and any supported sign-in flow across relaunch.
- Record actual content and errors, not just HTTP status or a green unit test.
  Compare startup and interactions with mobile Safari/Chrome.
