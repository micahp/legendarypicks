# Legendary Picks mobile

Expo opens native state, hometown, school and sport onboarding. Guest preferences, follows, and game picks stay in SQLite on the device. There is no account sync or pick settlement. Location is optional and used only to suggest a city. A user must confirm before it changes their saved home. Native screens use the LP API for games, player profiles, prop history, news and the college playoff field. Source articles open externally.

Search works offline. The city list includes the [2024 Census places and towns](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.2024.html), Alief and New York City boroughs. Schools use [IPEDS HD2024](https://nces.ed.gov/ipeds/datacenter/data/HD2024.zip) active two- and four-year institutions in the states and DC, plus Elsik High School. Campus IDs link to the LP college football team names in collegeTeams.json. Search coverage exceeds sports coverage.

The athlete snapshot uses [Sleeper player records](https://docs.sleeper.com/#players) from Dec 13, 2026, matched to LP by league, team and unique normalized player name. Each row holds LP ID, name, league, team and optional school ID. This is a partial snapshot of NFL and NBA affiliations. Refresh it before relying on later rosters. State players represent local team markets. A school connection represents an affiliation, without implying graduation.

## Native sports tools

Home, Scores and Props are tabs. Play links to UFC picks and lineups, the Bracket Challenge and Predict. More opens a sheet with Leagues, News, Predict, Esports, PWHL, the Bracket Challenge and UFC picks (`MORE` in `nativeRoutes.cjs`). These screens use the existing Legendary Picks API. Their deeper routes link into the native app where supported.

The native request client uses `https://legendarypicks.xyz/api` by default. An optional `EXPO_PUBLIC_LP_API_BASE` may point to another authorized HTTPS `/api` host. `EXPO_PUBLIC_LP_WEB_ORIGIN` configures first-party web links separately. Neither setting is a secret.

The app stores guest preferences in Expo SQLite and competition identifiers in AsyncStorage. There is no account sync. Expo Audio powers game radio, and the UFC optimizer can import a lineup file through the document picker.

## NBA weekly lineup internal preview

On a development Expo build, open **Play → NBA weekly lineup**. This native preview includes the weekly hub, searchable position-based creation, review, a device-local saved example, simulated live and final scoring, per-player game breakdown, and an example leaderboard. All data is synthetic, including illustrative teams, opponents, outcomes, projections and ranks; real player names are illustrative. No API calls, account submissions or production database writes occur. The preview uses a separate versioned local-storage key; it is not an account entry. Release builds hide the route unless `EXPO_PUBLIC_LP_NBA_LINEUP_PREVIEW=1` is explicitly set for an internal preview. Do not enable this flag for production. The app theme and Play navigation remain unchanged.

The rules/fixtures in `nbaWeeklyPreview.cjs` are presentation-only. The authoritative database-independent Python implementation is on `feat/nba-weekly-lineup-core` at `f69b489bdedab7565b75019d06b35411d47a9ee4`. The preview consumes explicit grouped `eligible_positions` arrays (G/F and F/C combinations included), not raw roster position labels. The future candidate adapter must use Python `position_eligibility` on the current canonical roster membership position and serialize the resulting set as an array. Unknown positions must be excluded or flagged, never guessed. The fixture combinations are illustrative, not verified roster assignments. Replace the fixture layer with authenticated, persisted contest DTOs after the API contract and weekly source data are verified. No real salary cap, entry lock or live feed is connected.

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
The lockfile is committed. Do not alter root dependencies or restart the
managed LP web/backend services.

### Optional environment overrides

No environment file is required. Native Home reads `https://legendarypicks.xyz/api` by default, using GET requests. To use a different authorized HTTPS API, set `EXPO_PUBLIC_LP_API_BASE` in `mobile/.env.local`. The optional `EXPO_PUBLIC_LP_WEB_ORIGIN` sets which web links count as first-party (defaults to the public site). These are independent settings; neither is a secret. Expo's Metro tunnel is not an API or frontend tunnel.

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

Once Metro and the phone are connected, edit a screen and reload/Fast Refresh. No Next.js deployment is needed for native changes.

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

The shell is `Mobile.js`. Tabs are Home, Scores, Props, Play, Profile and More. More opens a sheet. The others stay mounted after the first visit. Other screens open on top with a Back button. `screenFor` in `nativeRoutes.cjs` turns a path such as `/game/nba/1` or `/leagues/ufc?tab=lineup` into a tab or a screen. Leagues (`NativeLeagues.js`, `leagues.cjs`) lists every league and opens its standings, stat leaders or rankings. There is no WebView shell. `tabs.cjs` holds its old route rules and is used only by tests.

Home shows the reader's own state, schools and extra leagues between Live & upcoming and News & analysis. They come from onboarding (`HomeAreas` in `Boards.js`). Scores (`NativeScores.js`) and Props (`NativeProps.js`) are the full live boards for every league. Play lists UFC picks, UFC lineup, Bracket Challenge, Predict and your saved game picks. Search opens the people and team search (`Explore` in `Details.js`).

Screens written for the dark design use `themedSheet` and `useTint` from `themed.js`. Dark colors stay as written. Light colors come from the tables in `themeColors.cjs`. A new color in one of these screens needs a row there (tested in `tests/mergedShell.test.cjs`).

The UFC screen (`NativeUfc.js`) has Picks, Lineup and Leaderboards. Lineup (`NativeUfcLineup.js`) starts from your picked winners matched by name into the published DraftKings pool, can fill open spots with the existing optimizer, and saves on the phone only. Leaderboards show board names with no ranks until scoring exists.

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
