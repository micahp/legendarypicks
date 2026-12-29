const teams = ['Houston Empire', 'Houston Spartans'];
function nextSeries(matches, team, now) {
  if (!teams.includes(team)) return null;
  const rows = matches.filter(m => m && !m.finished &&
    /^(call of duty|cdl|cod)$/i.test(m.title) &&
    [m.teamA,m.teamB].includes(team) && m.teamA && m.teamB && m.teamA !== m.teamB &&
    (m.live || (Number.isFinite(m.startTime) && m.startTime > now)));
  return rows.find(m => m.live) || rows.sort((a,b) => a.startTime-b.startTime)[0] || null;
}
function pickKey(m) {
  return m?.psId != null ? 'ps:' + m.psId : m?.matchKey ? m.matchKey + '@' + m.startTime : null;
}
function pick(m, team, now) {
  if (!pickKey(m) || m.live || m.finished || !(m.startTime > now) ||
      ![m.teamA,m.teamB].includes(team)) return null;
  return {key:pickKey(m), team, at:now};
}
module.exports = {teams, nextSeries, pickKey, pick};
