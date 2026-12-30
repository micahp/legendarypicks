// app.json holds the app's settings and version. This only adds the commit the code came from,
// which Profile shows beside the version. Expo's build servers pass it in; elsewhere git knows it.
const { execSync } = require('child_process');

function commit() {
  const built = process.env.EAS_BUILD_GIT_COMMIT_HASH;
  if (built) return built.slice(0, 9);
  try {
    return execSync('git rev-parse --short=9 HEAD', { cwd: __dirname, stdio: ['ignore', 'pipe', 'ignore'], windowsHide: true }).toString().trim();
  } catch {
    return null;
  }
}

module.exports = ({ config }) => ({ ...config, extra: { ...config.extra, commit: commit() } });
