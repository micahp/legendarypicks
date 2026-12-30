# Legendary Picks on TestFlight

The iOS TestFlight workflow tests the selected commit and exports an isolated mobile app. Only a push to `release/ios` or an explicit manual upload from `dev` or `release/ios` requests a signed build. A manual run defaults to checks only. Normal dev pushes do nothing. This never submits for public review or deploys the backend. The app reads the production API by default. Check the Expo production environment for overrides.

## First setup

1. Confirm the Apple Developer team and register the explicit identifier `xyz.legendarypicks.mobile` with Push Notifications. Create or reuse the matching iOS app in App Store Connect. Copy its numeric Apple ID from App Information. If an existing listing uses another identifier, reconcile it with app.json and the staging check first.
2. In Expo, create or reuse the project with slug `legendary-picks`. Get its owner handle and project UUID from project settings. Check historical iOS build numbers before the first upload. If needed, initialize the remote counter to the last uploaded value with `eas build:version:set -p ios --profile testflight` from the staged directory.
3. On a trusted machine with Node 24, Git, Bash and ImageMagick, export EXPO_OWNER, EAS_PROJECT_ID and ASC_APP_ID. From the repo root, prepare the signed build inputs and inspect the archive locally. No Apple key goes in the checkout.

```bash
work=$(mktemp -d)
bash scripts/stage-testflight.sh "$work/app" --release
cd "$work/app"
export EAS_NO_VCS=1 EAS_PROJECT_ROOT="$PWD"
npm ci
npx eas-cli@28.5.0 login
npx eas-cli@28.5.0 project:info
npx eas-cli@28.5.0 build:inspect -p ios -e testflight -s archive -o "$work/archive"
```

Confirm the owner, project, app identifier and archive contents before proceeding. Only mobile sources, configuration and assets should appear. Run `npx eas-cli@28.5.0 credentials -p ios`, select testflight and configure the distribution certificate, App Store provisioning profile and App Store Connect API key for submissions. Configure APNs for push delivery. Complete Apple sign-in and two-factor authentication in the trusted session. Keep private keys and credentials out of chat, Git and logs.

4. In GitHub Settings → Environments, create `testflight`. Restrict deployments to the trusted branches dev and release/ios. Set environment variables EXPO_OWNER, EAS_PROJECT_ID and ASC_APP_ID. Store an Expo access token with access to this project as the environment secret EXPO_TOKEN. Protect release branch writes. The separate ios-check environment needs no credentials.
5. After the workflow lands on dev, run Actions → iOS TestFlight → Run workflow on dev with upload unchecked. Then use the upload checkbox on the approved commit or advance release/ios to it. The workflow waits for a finished EAS build and submits its specific ID. If submission alone fails, verify the ID in Expo and retry from the staged directory with `npx eas-cli@28.5.0 submit -p ios --profile testflight --id BUILD_ID --wait`. Check existing Expo jobs before retrying a timed-out workflow.

## Confirm delivery

In App Store Connect → TestFlight, wait for processing, answer export compliance questions and add the build to an internal group containing your Apple account. Enable automatic distribution for future uploads if desired. Install via TestFlight. Check Profile against the source commit, cold launch without Metro, live scores, email sign-in, background radio and notifications on the device. Report missing production services separately. External testers may require Beta App Review.
