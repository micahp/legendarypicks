# Legendary Picks mobile — native Home

Home and navigation are React Native code in this directory. Native Home launches without a web frontend and reads the existing API directly. Other tabs and deeper tools are temporarily WebView-based and open only when selected. No personalized onboarding or native contest submission is implemented here.

## Run on a device

Prerequisites: Node.js 22.13+, npm and Expo Go compatible with SDK 58.
Use a terminal in `mobile/`, not the repository root, for all Expo commands.
Windows PowerShell, macOS and Linux can run the development server; a Mac is
not required to preview on a physical iPhone.

### First-time setup

From the repository root:

```bash
cd mobile
npm install
npm run check:deps
npm test
npx expo login
```

Sign in to the same Expo account in Expo Go on your phone. The dependency
check and tests are development checks, not a physical-device smoke test.
There is no committed mobile lockfile at the time of this documentation update;
use npm install rather than npm ci for a fresh checkout. Do not alter root
dependencies or restart the managed LP web/backend services.

### Optional environment overrides

No environment file is required. Native Home reads `https://legendarypicks.xyz/api` by default, using GET requests. To use a different authorized HTTPS API, set `EXPO_PUBLIC_LP_API_BASE` in `mobile/.env.local`. The optional `EXPO_PUBLIC_LP_WEB_ORIGIN` affects legacy web tools only (defaults to the public site). These are independent settings; neither is a secret. Expo's Metro tunnel is not an API or frontend tunnel.

### Start Metro

Run **one** of the following from `mobile/`:

| Connection | Command |
| --- | --- |
| Phone and computer on the same network | `npx expo start --go` |
| Remote phone / cellular (ngrok; used in the December 12 session) | `npx expo start --go --tunnel ngrok` |
| Remote phone / cellular (SDK 58 default Expo tunnel) | `npx expo start --go --tunnel` |

If the ngrok dependency is missing and the CLI cannot install it automatically,
install it from `mobile/` without changing the project manifest or lockfile:

```bash
npm install --no-save --package-lock=false @expo/ngrok
npx expo start --go --tunnel ngrok
```

If the CLI specifically requires a global install, use `npm install -g @expo/ngrok`.
Keep the Expo terminal running. For a later session, return to `mobile/` and run
the chosen start command; reinstall dependencies only when needed.

### Open on your phone

- iOS: scan the current terminal QR code with the iPhone Camera app and tap
  Open in Expo Go.
- Android: scan the QR code in Expo Go.
- If using a launch URL instead, open the current CLI-generated Expo Go link
  on the phone. Do not reuse an old tunnel host, substitute the website URL,
  or guess a scheme/port from a successful HTTPS request. The remote server
  need not be listed under Development Servers or Projects.

Once Metro and the phone are connected, edit `NativeHome.js` or `App.js` and reload/Fast Refresh. No Next.js deployment is needed for native changes. Only explicitly opened legacy web tools depend on a web frontend deployment.

### Troubleshooting

- On LAN, check iOS Local Network permission for Expo Go and the computer's
  firewall. On cellular, use a tunnel rather than a private LAN IP.
- If the default SDK 58 tunnel fails, use the explicit ngrok command above.
  Both modes are documented in [Expo connection troubleshooting](https://docs.expo.dev/troubleshooting/development-server-connection/).
- If the QR/link is missing, run Expo in an interactive terminal and obtain
  the actual launch link from the current CLI session. Check the manifest,
  its launch asset URL, and whether Metro receives the phone's bundle request.
  A successful manifest HTTP response alone does not prove phone connectivity.
- Do not publish the project or change SDK versions merely to make a
  development server appear in Expo Go.
- To clear the Metro cache when needed, append `--clear` to the selected
  start command. Do not start a duplicate Metro session on the same port.

Optional local simulators: `npm run ios` (macOS/Xcode) or
`npm run android` (configured Android emulator).

## Native Home and navigation

Native Home (For You) renders from `NativeHome.js`. It is one scroll of sections, with no tabs or filters on the page. The first section, Get in the game, is a row of cards: UFC (only while a card is open for picks within a week) and the Bracket Challenge, whose state comes from `/api/brackets/cfp-2026`. With a UFC card open, the main event follows: pick a winner (saved with `POST /api/ufc/picks`, same device ID as the picks screen) and see the real crowd split from `/api/ufc/crowd` once you've picked. Live & upcoming, News & analysis, Fighters to watch and Featured player use the scoreboard, news, game story and featured APIs through `homeData.cjs`. Your people, Discover, Fan voices and the community boards are labeled samples from `previewContent.cjs`; there is no follow, community or poll API yet. Selection rules live in `forYou.cjs` (tested in `tests/forYou.test.cjs`). Pull to refresh. While the crowd split loads, Home shows a loading preview instead of a spinner that keeps its real footprint with pulsing zinc-800 bars, the web's skeleton rule (`Skeleton.js`, spec and state rule in `skeletonSpec.cjs`, tested in `tests/skeletonSpec.test.cjs`). A refresh keeps what is already on screen. UFC Pick'em shows the same kind of preview for the card, the fights, your record and each crowd split, and your record reads `—` when it can't be loaded rather than 0–0. The lineup shows a preview of the salary bar, six roster rows and the buttons while the pool loads.

Tabs are Home, Scores, Props, Compete and Profile (`tabs.cjs`, icons in `TabIcon.js`), from the homepage direction of December 25. Props opens the props screen. Compete opens a sheet with UFC picks, UFC lineup, Bracket Challenge and Predict. News is part of Home; the full News page, Esports, PWHL and refresh sit in the Profile sheet, beside its placeholder note. The UFC screen (`NativeUfc.js`) has Picks, Lineup and Leaderboards. Lineup (`NativeUfcLineup.js`) starts from your picked winners matched by name into the published DraftKings pool, can fill open spots with the existing optimizer, and saves on the phone only. Leaderboards show board names with no ranks until scoring exists. Other destinations still open existing web tools on demand. Verify the physical device, actual API payloads, navigation and event-lock behavior before claiming completion.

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

This wrapper preserves the current dark web palette; it does not implement
light mode, personalized onboarding/feed, native fantasy, notifications or
new backend services. It is not an App Store-ready release. Apple guideline
4.2 requires functionality beyond a repackaged website; review odds/contest
features, privacy, content rights, age ratings, and store rules before a
public submission. No production deployment or model changes are needed.
