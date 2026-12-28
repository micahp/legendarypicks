// The one card at the top of Home: the most useful thing to know or do right now about your
// competitions. Ranked: something live, then fresh results, then the next lock. Null when there is
// nothing to say, so Home opens on the news. No network, no React.
const { homeSummary, recordText, liveText } = require('./pickRecord.cjs');
const { livePicks } = require('./competitions.cjs');

const DAY = 24 * 3600 * 1000;

function homeLead({ picks = [], record, items = [], now = Date.now() }) {
  const liveDfs = items.find(i => i.kind === 'dfs' && i.status === 'live');
  const { live, ahead } = livePicks(picks, now);
  if (live.length || liveDfs) {
    const parts = [];
    if (live.length === 1) {
      // One game: say it plainly, e.g. "Spurs lead 54-50 · you're ahead".
      const [lead, standing, ...clock] = String(liveText(live[0]) || '').split(' · ');
      if (lead) parts.push(lead, [standing, ...clock].filter(Boolean).join(' · ').replace(/^./, c => c.toUpperCase()));
    }
    if (live.length > 1 || (live.length === 1 && !parts.length)) parts.push(`${ahead.length} of ${live.length} live picks are ahead`);
    if (liveDfs) parts.push(liveDfs.statusLabel.replace(/^Live · /, 'Fantasy: '));
    return { kind: 'live', kicker: 'LIVE NOW', title: parts[0], detail: parts.slice(1).join(' · ') || 'Scores update as the games go', action: 'record' };
  }
  const summary = homeSummary(picks, now);
  const finalDfs = items.find(i => i.kind === 'dfs' && i.status === 'final');
  if (summary.recentWins + summary.recentLosses) {
    return {
      kind: 'results', kicker: 'YOUR RESULTS',
      title: `You went ${summary.recentWins}-${summary.recentLosses} on your last picks`,
      detail: [`Record ${recordText(record)}`, finalDfs && finalDfs.statusLabel.replace(/^Final · /, 'Fantasy: ')].filter(Boolean).join(' · '),
      action: 'record',
    };
  }
  const next = items.filter(i => (i.status === 'open' || i.status === 'entered') && i.lockAt && i.lockAt - now < DAY)
    .sort((a, b) => a.lockAt - b.lockAt)[0];
  if (next) {
    return {
      kind: 'next', kicker: 'UP NEXT', title: next.title,
      detail: next.statusLabel, action: next.kind === 'dfs' ? 'dfs' : 'play', item: next,
    };
  }
  return null;
}

module.exports = { homeLead };
