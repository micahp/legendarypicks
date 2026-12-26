const TEAM_SPORTS = new Set(['nba','nhl','nfl','ncaaf','mlb','wc','lcup','mls','ligamx','unl','friendlies']);
const SNAPSHOT = new Set(['nba','nhl']);
const list = value => Array.isArray(value) ? value : [];
const scalar = value => typeof value === 'string' || typeof value === 'number' ? String(value) : '';
const present = value => scalar(value) !== '';
const tabPaths = (league, id, tab) => {
  const root = '/' + league + '/game/' + id;
  if (tab === 'Overview') return '/game/' + league + '/' + id + '/story';
  if (tab === 'Props') return '/game/' + league + '/' + id + '/props';
  if (tab === 'Game Info') return root + '/gameinfo';
  return root + (tab === 'Box Score' ? '/boxscore' : '/playbyplay');
};
function tabsFor(league) {
  return TEAM_SPORTS.has(league) ? ['Overview','Box Score','Play-by-Play','Game Info','Props'] : ['Overview'];
}
function header(detail, game = {}) {
  const state = detail?.state || game.rawState || game.state;
  const status = scalar(detail?.status_detail || detail?.status || game.status_detail || game.detail || game.status || game.state);
  const played = ['in','post','Live','Final'].includes(state) && !/postpon|cancel|abandon|suspend|walkover/i.test(status)
    && (state !== 'post' || game.completed !== false || detail?.final_score != null);
  const scores = state === 'in' || state === 'Live' ? detail?.live_score : detail?.final_score;
  const fallbackState = game.rawState || game.state;
  const sameState = fallbackState === state || ({Live:'in',Final:'post'})[fallbackState] === state;
  return {
    state, status, played,
    subtitle: scalar(detail?.subtitle || game.subtitle),
    start: detail?.start_time || game.date || game.time,
    teams: ['away','home'].map((side,i)=>({
      name: scalar(game[side]?.name || detail?.context?.[side+'_team'] || game.teams?.[i]),
      abbrev: scalar(game[side]?.abbrev || detail?.context?.[side+'_abbrev']),
      participant: game[side]?.participant,
      logo: game[side]?.logo,
      score: played ? scores?.[side] ?? (sameState ? game[side]?.score ?? game.scores?.[i] : null) : null,
      record: scalar(game[side]?.record),
    })),
  };
}
const STAT_LABELS = {
  fgm_fga:'Field goals',fg_pct:'Field goal %',tpm_tpa:'3-pointers',tp_pct:'3-point %',ftm_fta:'Free throws',ft_pct:'Free throw %',
  rebounds:'Rebounds',off_rebounds:'Offensive rebounds',assists:'Assists',steals:'Steals',blocks:'Blocks',turnovers:'Turnovers',
  fouls:'Fouls',fast_break_pts:'Fast break points',pts_in_paint:'Points in paint',largest_lead:'Largest lead',
  shots:'Shots',blocked_shots:'Blocked shots',hits:'Hits',faceoffs_won:'Faceoffs won',faceoff_pct:'Faceoff %',
  takeaways:'Takeaways',giveaways:'Giveaways',powerplay_goals:'Power play goals',powerplay_opps:'Power play opportunities',
  penalties:'Penalties',penalty_min:'Penalty minutes',
};
function snapshotStats(detail) {
  const rows=list(detail?.team_stats);
  const away=rows.find(r=>r.home_away==='away'),home=rows.find(r=>r.home_away==='home');
  if(!away || !home) return [];
  return Object.entries(STAT_LABELS).filter(([key])=>present(away[key])||present(home[key]))
    .map(([key,label])=>({label,away:away[key],home:home[key]}));
}
function collapseProps(props) {
  const seen=new Set();
  return list(props).filter(p=>{
    if(!p.result) return true;
    const key=String(p.market)+'|'+String(p.line);
    if(seen.has(key)) return false;
    seen.add(key);return true;
  });
}
module.exports={list,scalar,present,tabsFor,tabPaths,header,snapshotStats,collapseProps,SNAPSHOT};
