import React, { useContext } from 'react';
import { Pressable, ScrollView, View } from 'react-native';
import { Theme, T } from '../ui';
import TeamLogo from '../TeamLogo';
import { resolveTeamLogo } from '../teamLogos.cjs';
import { teamColor } from '../teamColors.cjs';
import { LEAGUE_LABEL, sides } from './scoreStrip.cjs';

// The app's copy of the website's homepage score strip (components/HomeEdition/ScoreStrip.tsx):
// one flat cell per game, thin dividers, league and status on top, then each team's logo,
// abbreviation and score. Takes cells from scoreStrip.cjs (fromEdition, fromNbaDfs).
const num = { fontVariant: ['tabular-nums'] };

function Logo({ league, abbrev }) {
  if (resolveTeamLogo(league, { abbrev })) return <TeamLogo league={league} team={{ abbrev }} size={18} />;
  // No bundled logo: the team's color chip, like the website.
  return <View accessible={false} style={{ width: 18, height: 18, borderRadius: 4, backgroundColor: teamColor(league, abbrev) }} />;
}

function TeamLine({ league, team, show, won, c }) {
  const ink = won ? c.fg : show ? c.muted : c.fg;
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
      <Logo league={league} abbrev={team.abbrev} />
      <T size={14} bold color={ink} numberOfLines={1}>{team.abbrev}</T>
      {show && team.score !== null && (
        <T size={14} bold={won} color={won ? c.fg : c.muted} style={[num, { marginLeft: 'auto', paddingLeft: 12 }]}>{String(team.score)}</T>
      )}
    </View>
  );
}

function Cell({ cell, first, onPress, c }) {
  const { show, awayWon, homeWon } = sides(cell);
  const labelColor = cell.phase === 'in' ? c.live : c.muted;
  const body = (
    <>
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginBottom: 4 }}>
        <T size={10} bold color={c.muted} style={{ letterSpacing: 0.8 }}>{LEAGUE_LABEL[cell.league] || String(cell.league || '').toUpperCase()}</T>
        <T size={12} bold={cell.phase !== 'pre'} color={labelColor} numberOfLines={1} style={{ flexShrink: 1 }}>{cell.label}</T>
      </View>
      <TeamLine league={cell.league} team={cell.away} show={show} won={awayWon} c={c} />
      <TeamLine league={cell.league} team={cell.home} show={show} won={homeWon} c={c} />
    </>
  );
  const style = { minWidth: 150, paddingHorizontal: 16, paddingVertical: 10, borderLeftWidth: first ? 0 : 1, borderColor: c.line, gap: 2 };
  const name = `${cell.away.abbrev} at ${cell.home.abbrev}, ${cell.label}`;
  return onPress
    ? <Pressable accessibilityRole="button" accessibilityLabel={name} onPress={() => onPress(cell)} style={style}>{body}</Pressable>
    : <View accessible accessibilityLabel={name} style={style}>{body}</View>;
}

// Props (keep stable; the app's Home uses this too):
//   cells   from scoreStrip.cjs: fromEdition (homepage rows, Central times) or fromNbaDfs (Eastern times)
//   onPress optional; makes each cell a button and is called with the cell (cell.link holds the
//           edition's game link), e.g. Home opens the game page
//   edge    'bottom' under a header (Home), 'both' inside a card (fantasy slates)
//   inset   the parent's horizontal padding, so the strip runs edge to edge
export default function ScoreStrip({ cells, onPress, edge = 'bottom', inset = 0 }) {
  const c = useContext(Theme);
  if (!cells?.length) return null;
  return (
    <View accessibilityLabel="Games" style={{ borderColor: c.line, borderBottomWidth: 1, borderTopWidth: edge === 'both' ? 1 : 0, marginHorizontal: -inset }}>
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        {cells.map((cell, i) => <Cell key={cell.key} cell={cell} first={i === 0} onPress={onPress} c={c} />)}
      </ScrollView>
    </View>
  );
}
