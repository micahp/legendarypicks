import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

export const catalog = JSON.parse(readFileSync(new URL('library.json', import.meta.url)))
export const digest = file => createHash('sha256').update(readFileSync(new URL(file, import.meta.url))).digest('hex')

function assess(item, request) {
  const fit = item.slots[request.slot] ?? 'review'
  if (item.team !== request.team || (item.opponent !== '*' && item.opponent !== request.opponent))
    return 'wrong-context'
  if (item.rights === 'test-only' || item.rights === 'blocked' || fit === 'reject') return 'excluded'
  if (item.rights !== 'cleared' || !item.credit || !item.source || !item.reviewer) return 'review'
  if (item.expires && !(Date.parse(item.expires) > Date.now())) return 'expired'
  if (!item.file || !item.sha256) return 'missing'
  try {
    if (digest(item.file) !== item.sha256) return 'changed'
  } catch (error) {
    if (error.code === 'ENOENT') return 'missing'
    throw error
  }
  if (fit === 'as-is' && ['photo', 'illustration'].includes(item.kind)) return 'reuse'
  return ['crop', 'background', 'reference-only'].includes(fit) ? fit : 'review'
}

export function lookup(request, items = catalog) {
  for (const key of ['league', 'player', 'team', 'opponent', 'slot'])
    if (!request[key] || request[key] === '*') throw Error('Specify ' + key)
  const matches = items.filter(i => i.league === request.league && i.player === request.player)
    .map(item => ({ ...item, action: assess(item, request) }))
  const order = ['reuse', 'crop', 'background', 'review', 'reference-only']
  const best = order.map(action => matches.find(m => m.action === action)).find(Boolean)
  return { action: best?.action ?? 'source-photo', usable: best?.action === 'reuse',
    selected: best?.id ?? null, matches }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const [league, player, team, opponent, slot] = process.argv.slice(2)
  console.log(JSON.stringify(lookup({ league, player, team, opponent, slot }), null, 2))
}
