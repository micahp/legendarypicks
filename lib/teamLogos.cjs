const { aliases, lowContrast, urls } = require('./teamLogoIndex.json');

const competitionGroups = {
  wc: ['national'],
  unl: ['national'],
  friendlies: ['national'],
  lcup: ['mls', 'ligamx'],
  cod: ['cdl', 'esports'],
  cdl: ['cdl', 'esports'],
  'call-of-duty': ['cdl', 'esports'],
};

function logoKey(value) {
  return typeof value === 'string'
    ? value.normalize('NFKD').toLowerCase().replace(/[^a-z0-9]/g, '')
    : '';
}

function resolveTeamLogo(league, team) {
  const key = league?.toLowerCase();
  const groups = Object.hasOwn(competitionGroups, key) ? competitionGroups[key] : [key];
  if (!team || team.pending || team.unavailable || !groups.some(group => Object.hasOwn(aliases, group))) return null;

  const participant = team.participant;
  if (participant?.state && participant.state !== 'named') return null;

  const url = typeof team.logo === 'string' && /^https:\/\/[^\s]+$/i.test(team.logo)
    ? team.logo : null;
  if (url && Object.hasOwn(urls, url)) return { asset: urls[url] };

  for (const value of [participant?.clubName, team.name, team.abbrev, team.code, team.team_code]) {
    const key = logoKey(value);
    if (!key) continue;
    if (groups[0] === 'cdl' && Object.hasOwn(aliases.cdl, key)) return { asset: aliases.cdl[key] };
    const matches = new Set(groups.flatMap(group => {
      const index = aliases[group];
      return index && Object.hasOwn(index, key) ? [index[key]] : [];
    }));
    if (matches.size === 1) return { asset: matches.values().next().value };
    if (matches.size > 1) break;
  }
  return url ? { uri: url } : null;
}

function logoBackground(asset, dark) {
  if (dark && lowContrast[asset] === 'dark') return '#F5F6F8';
  if (!dark && lowContrast[asset] === 'light') return '#27272A';
  return null;
}

function esportsLogoLeague(title) {
  return /^call[- ]of[- ]duty(?:$|:|[- ])/i.test(title) || /^cod$/i.test(title) ? 'cdl' : 'esports';
}

module.exports = { resolveTeamLogo, logoBackground, esportsLogoLeague };
