# Legendary Picks mobile (Phase 0)

An Expo-managed iOS/Android **internal preview** of the existing deployed web app.
Not the native consumer redesign in [MOBILE-ONBOARDING](../docs/specifications/MOBILE-ONBOARDING.md).
The existing site owns all pages, API calls and content. The native shell owns primary navigation. The app opens a configured HTTPS Next.js frontend; it does not package a Next.js server or access FastAPI directly. A network connection is required. Expo Go requires an explicit frontend origin. Production builds without an override use https://legendarypicks.xyz/. Dev routes appear only when the configured frontend serves them.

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

### Select the web environment (required for Expo Go)

Create `mobile/.env.local` (ignored by Git) with:

```dotenv
EXPO_PUBLIC_LP_WEB_ORIGIN=https://YOUR-CURRENT-DEV-FRONTEND-HOST
```

Replace the example with the actual authorized, phone-accessible HTTPS frontend origin. Verify it serves the current dev frontend and proxies `/api/*` to the intended dev backend. Do not use a historical temporary tunnel URL, an Expo Metro URL, or a raw backend address. Use `https://legendarypicks.xyz` only for a deliberate production-site preview. No credentials belong in this public variable. Reload the app after changing it; if Metro did not pick up the environment, restart only your own Expo session. Missing or invalid development configuration displays an error instead of opening production.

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

Once Metro and the phone are connected, native JS changes can use Fast Refresh.
The WebView loads the configured frontend origin. Web/backend edits require that origin to serve the updated code; an Expo tunnel only exposes Metro, not the LP web/API stack.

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

## Native navigation (Phase 0)

Home, Scores, Explore (/leagues), News and More are native tabs. More contains
Props, Predict, Esports and Brackets plus refresh. Profile and Fantasy are not
placeholder tabs. The initial WebView URL requests the explicit native-shell
mode. The shared Next.js document stores that choice in origin local storage
before the page renders, so client navigation and full-page reloads keep the
compact layout. Expo loads the configured frontend in its WebView, so frontend changes appear on the next WebView request after that origin serves the updated code. No
production deployment is part of this mobile change. The shared layout keeps
global player search and page-level tabs. Native tab navigation uses its named
route links, with HTTPS navigation as fallback. One WebView shares cookies and
storage; independent tab stacks and per-tab scroll restoration are not
implemented. Detail routes show Back for WebView history. Game details map to
Scores and athlete profiles to Explore regardless of their entry point.

On device, check all native destinations, active tab after in-page links and
system back, same-tab reselection, More dismissal, search, and that the web
header is compacted without hiding nested page tabs. Check the actual
deployed DOM, not just the checked-in Layout. Verify large text and keyboard
interaction as well as Android back. The current implementation has not been
run on a native device by the author.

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
