// Earned collectibles: the words and numbers on a card, kept out of the views so they can be tested.
// Spec: docs/specifications/EARNED-COLLECTIBLES.md. The server decides what was earned; this file
// only formats what it sends.

const SHARE_ORIGIN = 'https://legendarypicks.xyz';
const MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];

// '2026-12-28' -> 'DEC 28 2026'. A calendar date, so no time zone shift.
function cardDate(isoDate) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(isoDate || ''));
  if (!m) return '';
  return `${MONTHS[Number(m[2]) - 1]} ${Number(m[3])} ${m[1]}`;
}

// Epoch ms -> '8:42 PM' in the phone's own time zone (the fan saw it happen there).
function clockTime(ms, locale) {
  if (!Number.isFinite(ms)) return '';
  try {
    return new Date(ms).toLocaleTimeString(locale, { hour: 'numeric', minute: '2-digit' });
  } catch {
    const d = new Date(ms);
    const h = d.getHours() % 12 || 12;
    return `${h}:${String(d.getMinutes()).padStart(2, '0')} ${d.getHours() < 12 ? 'AM' : 'PM'}`;
  }
}

function matchup(card) {
  return [card && card.away, card && card.home].filter(Boolean).join(' vs ');
}

// 'EDM vs CGY · DEC 28 2026'
function footer(card) {
  return [matchup(card), cardDate(card && card.gameDate)].filter(Boolean).join(' · ');
}

// 'Connor McDavid' -> { first: 'Connor', last: 'McDavid' }; a team keeps its full name on one line.
function nameLines(card) {
  const name = String((card && card.name) || '').trim();
  if (!name) return { first: '', last: '' };
  if (card.subject === 'team') {
    const parts = name.split(/\s+/);
    return parts.length > 1 ? { first: parts.slice(0, -1).join(' '), last: parts[parts.length - 1] } : { first: '', last: name };
  }
  const parts = name.split(/\s+/);
  if (parts.length === 1) return { first: '', last: parts[0] };
  return { first: parts[0], last: parts.slice(1).join(' ') };
}

function headline(card) {
  if (!card) return '';
  if (card.kind === 'game_night') return 'Added to collection';
  if (card.kind === 'standard') return 'Standard pack';
  if (card.kind === 'welcome') return 'Welcome pack';
  return 'You called it!';
}

// The line under "You called it!" on the game page.
function bannerLine(card) {
  if (!card) return '';
  if (card.subject === 'team') return `${card.teamName || card.team} won`;
  const last = nameLines(card).last || card.name;
  return card.ribbon === 'Next goal scorer' ? `${last} scored next` : card.statLine || last;
}

// The two rows on the back of a called-it card. Missing times are left out, never invented.
function timeline(card, locale) {
  const rows = [];
  if (Number.isFinite(card && card.lockedAt)) rows.push({ time: clockTime(card.lockedAt, locale), label: 'Pick locked' });
  if (Number.isFinite(card && card.eventAt)) rows.push({ time: clockTime(card.eventAt, locale), label: card.eventLabel || 'Final' });
  return rows;
}

// '2.8%' when the server sent a percent (20 fans or more), else the count sentence alone.
function rarityHeadline(card) {
  const r = card && card.rarity;
  if (!r) return null;
  return { big: r.percent != null ? `${r.percent}%` : null, text: r.text };
}

function shareUrl(card) {
  return card && card.code ? `${SHARE_ORIGIN}/c/${encodeURIComponent(card.code)}` : null;
}

function shareMessage(card) {
  const url = shareUrl(card);
  if (!card || !url) return null;
  if (card.kind === 'standard') return 'I collected ' + card.name + ' on Legendary Picks. ' + url;
  const what = card.subject === 'team'
    ? `I called ${card.teamName || card.team} to win`
    : card.ribbon === 'Next goal scorer' ? `I called ${card.name} to score next` : `${card.name}, ${card.ribbon}`;
  return `${what} (${footer(card)}). ${url}`;
}

function packSubtitle(pack) {
  if (!pack) return '';
  if (pack.kind === 'standard') return 'Three game winners';
  if (pack.kind === 'welcome') return 'Free welcome pack';
  return `${pack.picksCorrect} of ${pack.picksTotal} picks correct`;
}

// Cards for one game, called-it first, newest first; voided cards drop out of the banner.
function gameCards(collection, league, gameId) {
  const cards = (collection && collection.cards) || [];
  return cards.filter(c => c.league === league && String(c.gameId) === String(gameId) && c.status !== 'void')
    .sort((a, b) => (a.kind === 'called_it' ? 0 : 1) - (b.kind === 'called_it' ? 0 : 1) || (b.createdAt || 0) - (a.createdAt || 0));
}

// One recent final as a line in the welcome-pack chooser: 'VGK 3, MIN 4 · DEC 28 2026'.
function welcomeGameLine(game) {
  if (!game) return '';
  const score = Number.isFinite(game.awayScore) && Number.isFinite(game.homeScore)
    ? `${game.away} ${game.awayScore}, ${game.home} ${game.homeScore}` : `${game.away} vs ${game.home}`;
  return [score, cardDate(game.gameDate)].filter(Boolean).join(' · ');
}

function sealedPacks(collection) {
  return ((collection && collection.packs) || []).filter(p => !p.openedAt);
}

// The fan's live next-goal state on a game page.
function nextGoalState(options) {
  if (!options) return { kind: 'loading' };
  const picks = options.picks || [];
  const open = picks.find(p => p.settledAt == null);
  if (open) return { kind: 'locked', pick: open };
  if (options.state === 'in') return { kind: 'open' };
  return { kind: options.state === 'post' ? 'final' : 'not_started' };
}

function pickResultText(pick) {
  if (!pick) return '';
  if (pick.result === 'win') return 'Called it';
  if (pick.result === 'loss') return pick.goalScorer ? `${pick.goalScorer} scored` : 'Missed';
  if (pick.result === 'void') return pick.voidReason === 'no_goal_after_lock' ? 'No goal after your pick' : 'Not graded';
  return 'Locked';
}

module.exports = {
  SHARE_ORIGIN, cardDate, clockTime, matchup, footer, nameLines, headline, bannerLine, timeline,
  rarityHeadline, shareUrl, shareMessage, packSubtitle, welcomeGameLine, gameCards, sealedPacks, nextGoalState, pickResultText,
};
