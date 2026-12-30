#!/usr/bin/env bash
# Stage only committed app inputs in a new directory outside the checkout.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
dest=${1:?Supply a new absolute directory outside the repo}
mode=${2:---check}
[[ "$dest" = /* && "$(realpath -m "$dest")/" != "$PWD/"* ]] || exit 2
[[ "$mode" = --check || "$mode" = --release ]] || exit 2
mkdir "$dest"
git archive HEAD:mobile | tar -x -C "$dest" --exclude=tests --exclude='*.md' --exclude='.env*'
cd "$dest"
# Fail closed if the mobile tree gains credentials or a new file type.
bad=$(find . ! -type d ! \( -type f \( -name '*.js' -o -name '*.jsx' -o -name '*.cjs' -o -name '*.png' -o -name '*.webp' -o -name .gitignore -o -path './assets/team-logos/index.json' -o -path './app.json' -o -path './eas.json' -o -path './package.json' -o -path './package-lock.json' -o -path './athletes.json' -o -path './cities.json' -o -path './collegeTeams.json' -o -path './radio-listen.json' -o -path './schools.json' \) \) -print)
[[ -z "$bad" ]] || { echo "Unexpected archive inputs: $bad" >&2; exit 1; }
git -C "$OLDPWD" show 'HEAD:assets/Legendary Picks Logo Icon.png' | convert - -resize 1024x1024! -background '#0f0f11' -alpha remove -alpha off PNG24:assets/ios.png
export EAS_BUILD_GIT_COMMIT_HASH="$(git -C "$OLDPWD" rev-parse HEAD)"
node - "$mode" <<'JS'
const fs = require('node:fs');
const app = require('./app.json');
const eas = require('./eas.json');
const config = require('./app.config.js')({ config: app.expo });
if (config.ios.bundleIdentifier !== 'xyz.legendarypicks.mobile') throw Error('Verify new Apple bundle ID first');
config.ios.icon = './assets/ios.png';
if (process.argv[2] === '--release') {
  const { EXPO_OWNER: owner, EAS_PROJECT_ID: projectId, ASC_APP_ID: ascAppId } = process.env;
  if (!/^[a-z0-9_-]+$/i.test(owner || '')) throw Error('Set EXPO_OWNER');
  if (!/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(projectId || '')) throw Error('Set EAS_PROJECT_ID');
  if (!/^[1-9]\d+$/.test(ascAppId || '')) throw Error('Set numeric ASC_APP_ID');
  config.owner = owner;
  config.extra.eas = { ...config.extra.eas, projectId };
  eas.submit.testflight.ios.ascAppId = ascAppId;
}
fs.writeFileSync('app.json', JSON.stringify({ expo: config }, null, 2));
fs.writeFileSync('eas.json', JSON.stringify(eas, null, 2));
// Freeze the source SHA since the isolated directory has no Git history.
fs.unlinkSync('app.config.js');
JS
