const test = require("node:test");
const assert = require("node:assert/strict");
const { createChecks, delayAfter, MAX_TRIES } = require("../liveChecks.cjs");

const settle = async () => { for (let i = 0; i < 8; i++) await Promise.resolve(); };
// Timers that only fire when the test says so.
function clock() {
  let queue = [];
  return { later: (fn, ms) => { const t = { fn, ms }; queue.push(t); return t; }, cancel: (t) => { queue = queue.filter((x) => x !== t); },
    waits: () => queue.map((t) => t.ms), tick: async () => { const due = queue; queue = []; due.forEach((t) => t.fn()); await settle(); } };
}

test("one failed check is asked again and shows up once the connection is back", async () => {
  const c = clock(), seen = [];
  const answers = [null, new Error("offline"), true];
  const checks = createChecks(async () => { const a = answers.shift(); if (a instanceof Error) throw a; return a; }, c);
  checks.watch(["pwhl-team:12"], (r) => seen.push(r));
  await settle();
  assert.deepEqual(checks.results, {}, "no answer is not remembered as no");
  assert.deepEqual(c.waits(), [2000]);
  await c.tick();
  assert.deepEqual(c.waits(), [5000]);
  await c.tick();
  assert.deepEqual(seen, [{ "pwhl-team:12": true }]);
  assert.deepEqual(c.waits(), [], "it stops once answered");
});

test("a real no is kept and not asked again", async () => {
  const c = clock(); let asked = 0;
  const checks = createChecks(async () => { asked++; return false; }, c);
  checks.watch(["x"], () => {});
  await settle();
  checks.watch(["x"], () => {});
  await settle();
  assert.equal(asked, 1);
  assert.deepEqual(checks.results, { x: false });
  assert.deepEqual(c.waits(), []);
});

test("two screens share one request, and leaving a screen stops its retries", async () => {
  const c = clock(); let asked = 0;
  const checks = createChecks(async () => { asked++; return null; }, c);
  const a = checks.watch(["x"], () => {}), b = checks.watch(["x"], () => {});
  await settle();
  assert.equal(asked, 1);
  a(); b();
  await c.tick();
  assert.equal(asked, 1);
});

test("retries slow down and end", async () => {
  assert.deepEqual([1, 2, 3, 4, 5, 9].map(delayAfter), [2000, 5000, 15000, 30000, 60000, 60000]);
  const c = clock(); let asked = 0;
  createChecks(async () => { asked++; return null; }, c).watch(["x"], () => {});
  await settle();
  for (let i = 0; i < 20; i++) await c.tick();
  assert.equal(asked, MAX_TRIES);
});
