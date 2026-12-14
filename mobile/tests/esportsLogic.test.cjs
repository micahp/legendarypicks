const test = require('node:test');
const assert = require('node:assert/strict');
const L = require('../esportsLogic.cjs');

const NOW = Date.parse('2026-12-12T18:00:00Z');
const HOUR = 3600 * 1000;

const yt = (id, extra = {}) => ({ platform: 'youtube', channel: id, url: `https://youtu.be/${id}`, embedUrl: `https://www.youtube.com/embed/${id}`, online: true, ...extra });
const twitch = (channel, extra = {}) => ({ platform: 'twitch', channel, url: `https://twitch.tv/${channel}`, online: true, ...extra });

test('embedSrcFor refuses dark channels and adds autoplay/parent params', () => {
  assert.equal(L.embedSrcFor({ platform: 'twitch', channel: 'x', online: false }), null);
  assert.equal(L.embedSrcFor(yt('abc', { embedUrl: 'https://www.youtube.com/embed/abc?rel=0' })), 'https://www.youtube.com/embed/abc?rel=0&autoplay=1&mute=1');
  assert.equal(L.embedSrcFor(twitch('caedrel')), 'https://player.twitch.tv/?channel=caedrel&parent=legendarypicks.xyz&muted=false');
  assert.equal(L.embedSrcFor({ platform: 'vimeo', channel: 'x', online: true }), null);
});

test('playableSources keeps one embeddable source per platform, in backend order', () => {
  const watch = { ...twitch('a'), alternates: [yt('ytid'), twitch('b'), { platform: 'kick', channel: 'k', online: false }] };
  const out = L.playableSources(watch);
  assert.deepEqual(out.map(s => s.platform), ['twitch', 'youtube']);
});

test('a provider-live match with no broadcast identity still gets a live card', () => {
  const m = { title: 'LCK', league: 'lck', teamA: 'T1', teamB: 'GEN', startTime: NOW - HOUR, live: true, finished: false, watch: twitch('lck') };
  const views = L.buildBroadcastViews([m], [m], NOW);
  assert.equal(views.length, 1);
  assert.equal(views[0].state, 'live');
});

test('a finished game holds its place with Up Next when the next game is on the same stream', () => {
  const base = { streamKey: 'yt:stream1', eventId: 7, title: 'CDL', league: 'cdl', watch: { ...yt('stream1'), online: true }, prominence: 1 };
  const done = { ...base, teamA: 'A', teamB: 'B', startTime: NOW - 2 * HOUR, live: false, finished: true, psId: 1 };
  const next = { ...base, teamA: 'C', teamB: 'D', startTime: NOW + 30 * 60 * 1000, live: false, finished: false, psId: 2 };
  const views = L.buildBroadcastViews([done, next], [], NOW);
  assert.equal(views.length, 1);
  assert.equal(views[0].state, 'gap');
  assert.equal(views[0].match.teamA, 'A');
  assert.equal(views[0].upNext.teamA, 'C');
});

test('a scheduled game shows as Starting soon once its start has passed, within the lag window', () => {
  const m = { streamKey: 'twitch:x', eventId: 9, title: 'Val', league: 'val', teamA: 'P', teamB: 'Q', startTime: NOW - 10 * 60 * 1000, live: false, finished: false, watch: twitch('x'), psId: 3 };
  const views = L.buildBroadcastViews([m], [], NOW);
  assert.equal(views[0].state, 'starting');
});

test('a scheduled game far in the future is not shown yet', () => {
  const m = { streamKey: 'twitch:x', eventId: 9, title: 'Val', league: 'val', teamA: 'P', teamB: 'Q', startTime: NOW + 5 * HOUR, live: false, finished: false, watch: twitch('x'), psId: 3 };
  assert.deepEqual(L.buildBroadcastViews([m], [], NOW), []);
});

test('watchable broadcasts rank above unwatchable ones, then by viewers', () => {
  const dark = { title: 'Dark', league: 'x', teamA: 'A', teamB: 'B', startTime: NOW - HOUR, live: true, finished: false, watch: null, psId: 10, prominence: 99 };
  const small = { title: 'Small', league: 'x', teamA: 'C', teamB: 'D', startTime: NOW - HOUR, live: true, finished: false, watch: { ...twitch('s'), viewers: 650 }, psId: 11 };
  const big = { title: 'Big', league: 'x', teamA: 'E', teamB: 'F', startTime: NOW - HOUR, live: true, finished: false, watch: { ...twitch('b'), viewers: 38000 }, psId: 12 };
  const views = L.buildBroadcastViews([], [dark, small, big], NOW);
  assert.deepEqual(views.map(v => v.match.title), ['Big', 'Small', 'Dark']);
});

test('formatters match the web output', () => {
  assert.equal(L.fmtCountdown(3725 * 1000), '1:02:05');
  assert.equal(L.fmtCountdown(65 * 1000), '1:05');
  assert.equal(L.fmtCountdown(-5000), '0:00');
  assert.equal(L.fmtViewers(38000), '38K');
  assert.equal(L.fmtViewers(38500), '38.5K');
  assert.equal(L.fmtViewers(1200000), '1.2M');
  assert.equal(L.fmtViewers(650), '650');
  assert.equal(L.watchLabel('kick'), 'kick');
});

test('playerDocument embeds the source and escapes attribute characters', () => {
  const doc = L.playerDocument('https://x.test/?a=1&b="2"');
  assert.ok(doc.includes('src="https://x.test/?a=1&amp;b=&quot;2&quot;"'));
  assert.ok(doc.includes('allowfullscreen'));
});

test('splitSchedule: scheduled soonest first, results latest first, live excluded', () => {
  const a = { teamA: 'A', startTime: NOW + 2 * HOUR, finished: false, live: false };
  const b = { teamA: 'B', startTime: NOW + HOUR, finished: false, live: false };
  const live = { teamA: 'L', startTime: NOW - HOUR, finished: false, live: true };
  const r1 = { teamA: 'R1', startTime: NOW - 5 * HOUR, endTime: NOW - 4 * HOUR, finished: true, live: false };
  const r2 = { teamA: 'R2', startTime: NOW - 2 * HOUR, finished: true, live: false };
  const { scheduled, results } = L.splitSchedule([a, live, b, r1, r2]);
  assert.deepEqual(scheduled.map(m => m.teamA), ['B', 'A']);
  assert.deepEqual(results.map(m => m.teamA), ['R2', 'R1']);
});

test('groupByLocalDay: one heading per calendar day, in order', () => {
  const day1 = new Date(2026, 11, 12, 20, 0).getTime();
  const day1b = new Date(2026, 11, 12, 9, 0).getTime();
  const day2 = new Date(2026, 11, 13, 10, 0).getTime();
  const now = new Date(2026, 11, 12, 12, 0).getTime();
  const groups = L.groupByLocalDay([
    { teamA: 'x', startTime: day1, finished: false },
    { teamA: 'y', startTime: day2, finished: false },
    { teamA: 'z', startTime: day1b, finished: false },
  ], 'asc', now);
  assert.equal(groups.length, 2);
  assert.equal(groups[0].label, 'Today');
  assert.deepEqual(groups[0].matches.map(m => m.teamA), ['x', 'z']);
  assert.equal(groups[1].label, 'Tomorrow');
});
