// Live checks for the app and the website. A real answer, yes or no, is kept for the session. No
// answer (offline, too slow, a server error, an empty list) is never kept: nothing unverified is
// shown, and the check runs again by itself while something on screen is waiting for it.
// No network and no React here: `run(check)` returns true, false, or null for no answer.
const DELAYS_MS = [2000, 5000, 15000, 30000, 60000];
const MAX_TRIES = 10;
const delayAfter = (tries) => DELAYS_MS[Math.min(tries, DELAYS_MS.length) - 1];

function createChecks(run, { later = setTimeout, cancel = clearTimeout } = {}) {
  const results = {};
  const pending = {};
  function ask(check) {
    return pending[check] = pending[check] || Promise.resolve().then(() => run(check)).catch(() => null).then((answer) => {
      delete pending[check];
      if (answer === true || answer === false) results[check] = answer;
      return check in results;
    });
  }
  // Calls onChange after each new answer. Returns a function that stops waiting.
  function watch(checks, onChange) {
    let active = true;
    const timers = new Set();
    const attempt = (check, tries) => ask(check).then((answered) => {
      if (!active) return;
      if (answered) return onChange({ ...results });
      if (tries >= MAX_TRIES) return;
      const timer = later(() => { timers.delete(timer); if (active) attempt(check, tries + 1); }, delayAfter(tries));
      timers.add(timer);
    });
    for (const check of checks) if (!(check in results)) attempt(check, 1);
    return () => { active = false; timers.forEach((t) => cancel(t)); };
  }
  return { results, watch };
}
module.exports = { createChecks, delayAfter, MAX_TRIES };
