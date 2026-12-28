import test from 'node:test'
import assert from 'node:assert/strict'
import { catalog, digest, lookup } from './library.mjs'

const request = { league:'nfl', player:'fixture:corum', team:'LAR', opponent:'SEA', slot:'hero' }
// Synthetic approval for exercising selection only. No catalog edits.
const sample = { ...catalog[0], reviewer:'unit-test', rights:'cleared' }
const select = (...rows) => lookup(request, rows)

test('original reference and output are intact and excluded from publication', () => {
  assert.equal(digest('homepage.webp'), '7e89496bb20cd2c0e1cd7981a42a4a34bc06544e2db1aba83c9ece4cb494dee1')
  assert.equal(digest(sample.file), sample.sha256)
  assert.equal(lookup(request).usable, false)
  assert.deepEqual(lookup(request).matches.map(m => m.action), ['excluded','wrong-context'])
})
test('reuse precedes crop, then background work, then reference only', () => {
  const variant = hero => ({...sample, id:hero, slots:{hero}})
  const rows = ['reference-only','background','crop','as-is'].map(variant)
  for (const expected of ['reuse','crop','background','reference-only']) {
    assert.equal(select(...rows).action, expected)
    assert.equal(select(...rows).usable, expected === 'reuse')
    rows.pop()
  }
  assert.equal(select().action, 'source-photo')
})
test('different contexts, unreviewed and damaged assets cannot be reused', () => {
  for (const patch of [{league:'nba'}, {player:'other'}, {team:'BUF'}, {opponent:'CLE'},
    {rights:'pending'}, {expires:'2020-01-01'}, {file:'absent.png'}, {sha256:'bad'},
    {reviewer:''}, {credit:''}, {slots:{hero:'reject'}}, {slots:{mobile:'as-is'}}])
    assert.equal(select({...sample, ...patch}).usable, false, JSON.stringify(patch))
  assert.equal(select({...sample, opponent:'*'}).usable, true)
  assert.throws(() => lookup({...request, player:''}), /player/)
})
