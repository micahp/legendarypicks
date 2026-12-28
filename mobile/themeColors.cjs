// The sports screens are written in dark colours. These tables give the light
// colour for each one. The same dark value can be text, a fill or a border, and
// each needs its own light value, so the tables are split by role.
const ink = {
  '#e5e5e5': '#0B0B0C', '#fafafa': '#0B0B0C', '#e4e4e7': '#0B0B0C', '#f4f4f5': '#0B0B0C', '#ffffff': '#0B0B0C',
  '#d4d4d8': '#27272A',
  '#a1a1aa': '#535D6C', '#9ca3af': '#535D6C', '#b5b5bf': '#535D6C', '#92929c': '#535D6C',
  '#71717a': '#606977', '#52525b': '#68717F', '#3f3f46': '#68717F',
  '#22c55e': '#0959C8', '#bbf7d0': '#0959C8',
  '#4ade80': '#166534', '#34d399': '#166534', '#6ee7b7': '#166534',
  '#f87171': '#B91C1C', '#fca5a5': '#B91C1C', '#fecaca': '#B91C1C', '#ef4444': '#B91C1C', '#ff3d71': '#B01838',
  '#fbbf24': '#92400E', '#fcd34d': '#92400E', '#f59e0b': '#92400E',
  '#0f0f11': '#FFFFFF', '#09090b': '#FFFFFF', '#0a0a0b': '#FFFFFF', // text on an accent button
  '#84ff00': '#0959C8',
};
const fill = {
  '#0a0a0b': '#FFFFFF', '#0f0f11': '#FFFFFF', '#09090b': '#FFFFFF',
  '#121214': '#F5F6F8', '#18181b': '#F5F6F8',
  '#27272a': '#E6E9EE', '#3f3f46': '#D5D9E0', '#52525b': '#9CA3AF', '#71717a': '#7B8492',
  '#a1a1aa': '#535D6C', '#d4d4d8': '#27272A',
  '#14532d': '#DCE9FF', '#12301d': '#EAF2FF', '#202520': '#EAF2FF',
  '#22c55e': '#0959C8', '#16a34a': '#0959C8', '#166534': '#0959C8', '#84ff00': '#0959C8',
  '#10b981': '#15803D', '#34d399': '#15803D',
  '#f87171': '#DC2626', '#f59e0b': '#B45309',
  '#450a0a': '#FDECEC', '#3f1518': '#FDECEC', '#2a1214': '#FDECEC', '#2a2010': '#FEF5E0',
};
const line = {
  '#18181b': '#E3E3E6', '#27272a': '#E3E3E6', '#3f3f46': '#CDD1D8',
  '#22c55e': '#0959C8', '#14532d': '#BBD3F7', '#3f5343': '#BBD3F7',
  '#065f46': '#86C9A0', '#7f1d1d': '#F3B4B4',
};
const washes = [
  [/^rgba\(24,24,27,/, '#F5F6F8'],
  [/^rgba\(39,39,42,/, '#E6E9EE'],
  [/^rgba\(6,78,59,/, '#E7F6EC'],
];
const tables = { ink, fill, line };

function lightColor(value, role) {
  if (typeof value !== 'string') return value;
  const flat = value.toLowerCase().replace(/\s/g, '');
  return tables[role][flat] || washes.find(([dark]) => dark.test(flat))?.[1] || value;
}
const roleOf = key => key === 'backgroundColor' ? 'fill' : /^border.*Color$/.test(key) ? 'line' : /color$/i.test(key) ? 'ink' : null;
function lightStyles(styles) {
  return Object.fromEntries(Object.entries(styles).map(([name, style]) => [name,
    Object.fromEntries(Object.entries(style).map(([key, value]) => {
      const role = roleOf(key);
      return [key, role ? lightColor(value, role) : value];
    }))]));
}
module.exports = { lightColor, lightStyles };
