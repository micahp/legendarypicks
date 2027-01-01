// Mobile uses the typed follow set for both the picker and Profile. Keep the ordered
// league list and sport labels for score feeds and older clients on the v2 wire format.
const { LEAGUE_CHOICES, leagueEntity, keyOf, onIds, setFollow, sportLabels, INTROS } = require("./discovery.cjs");

function reconcileLeagues(p) {
  const followSet = { ...p.followSet };
  // Older clients dropped the roster ID when saving a PWHL athlete.
  for (const { entity } of INTROS) {
    if (!entity.teamId) continue;
    const key = keyOf(entity);
    const prior = followSet[key];
    if (prior?.entity && !prior.entity.teamId && prior.entity.team === entity.team)
      followSet[key] = { ...prior, entity: { ...prior.entity, teamId: entity.teamId } };
  }
  const leagues = new Set(p.leagues || []);
  let leaguesAt = p.leaguesAt || 0;
  for (const { id } of LEAGUE_CHOICES) {
    const entity = leagueEntity(id);
    const key = keyOf(entity);
    const record = followSet[key];
    if (record) {
      // Explicit removals survive legacy snapshots that still contain the league.
      if (record.on) leagues.add(id);
      else leagues.delete(id);
      leaguesAt = Math.max(leaguesAt, record.at || 0);
    } else if (leagues.has(id)) {
      // A migrated choice must never beat a deliberate action from another device.
      followSet[key] = { entity, on: true, at: 0 };
    }
  }
  const ids = [...leagues];
  return { ...p, leagues: ids, leaguesAt, sports: sportLabels(ids), followSet, follows: onIds(followSet) };
}

function changeFollow(p, entity, on, now = Date.now()) {
  if (entity.type !== "league") return setFollow(p, entity, on, now);
  const at = Math.max(now, (p.leaguesAt || 0) + 1);
  const leagues = on ? [...new Set([...p.leagues, entity.id])] : p.leagues.filter(id => id !== entity.id);
  return { ...setFollow(p, entity, on, at), leagues, leaguesAt: at, sports: sportLabels(leagues) };
}

module.exports = { reconcileLeagues, changeFollow };
