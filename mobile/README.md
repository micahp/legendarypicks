# Legendary Picks mobile — Phase 1 pilot

Expo opens native state, hometown, school and sport onboarding. Guest preferences, follows, and game picks stay in SQLite on the device. There is no account sync or pick settlement. Location is optional and used only to suggest a city. A user must confirm before it changes their saved home. Native screens use the LP API for games, player profiles, prop history, news and the college playoff field. Source articles open externally.

Search works offline. The city list includes the [2024 Census places and towns](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.2024.html), Alief and New York City boroughs. Schools use [IPEDS HD2024](https://nces.ed.gov/ipeds/datacenter/data/HD2024.zip) active two- and four-year institutions in the states and DC, plus Elsik High School. Campus IDs link to the LP college football team names in collegeTeams.json. Search coverage exceeds sports coverage.

The athlete snapshot uses [Sleeper player records](https://docs.sleeper.com/#players) from Dec 13, 2026, matched to LP by league, team and unique normalized player name. Each row holds LP ID, name, league, team and optional school ID. This is a partial snapshot of NFL and NBA affiliations. Refresh it before relying on later rosters. State players represent local team markets. A school connection represents an affiliation, without implying graduation.

## Native sports tools

The Home tab keeps state and school personalization. Profile links to the native Props board, Predictions, esports live watch, UFC picks and lineups, College Playoff, and sports news screens. These screens use the existing Legendary Picks API. Their deeper routes link into the native app where supported.

The native request client uses `https://legendarypicks.xyz/api` by default. An optional `EXPO_PUBLIC_LP_API_BASE` may point to another authorized HTTPS `/api` host. `EXPO_PUBLIC_LP_WEB_ORIGIN` configures first-party web links separately. Neither setting is a secret.

The app stores guest preferences in Expo SQLite and competition identifiers in AsyncStorage. There is no account sync. Expo Audio powers game radio, and the UFC optimizer can import a lineup file through the document picker.

## NBA weekly lineup internal preview

On a development Expo build, open **Play → NBA weekly lineup**. This native preview includes the weekly hub, searchable position-based creation, review, a device-local saved example, simulated live and final scoring, per-player game breakdown, and an example leaderboard. All data is synthetic, including illustrative teams, opponents, outcomes, projections and ranks; real player names are illustrative. No API calls, account submissions or production database writes occur. The preview uses a separate versioned local-storage key; it is not an account entry. Release builds hide the route unless `EXPO_PUBLIC_LP_NBA_LINEUP_PREVIEW=1` is explicitly set for an internal preview. Do not enable this flag for production. The app theme and Play navigation remain unchanged.

The rules/fixtures in `nbaWeeklyPreview.cjs` are presentation-only. The authoritative database-independent Python implementation is on `feat/nba-weekly-lineup-core` at `f69b489bdedab7565b75019d06b35411d47a9ee4`. The preview consumes explicit grouped `eligible_positions` arrays (G/F and F/C combinations included), not raw roster position labels. The future candidate adapter must use Python `position_eligibility` on the current canonical roster membership position and serialize the resulting set as an array. Unknown positions must be excluded or flagged, never guessed. The fixture combinations are illustrative, not verified roster assignments. Replace the fixture layer with authenticated, persisted contest DTOs after the API contract and weekly source data are verified. No real salary cap, entry lock or live feed is connected.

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
