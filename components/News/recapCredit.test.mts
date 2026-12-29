// node --test components/News/recapCredit.test.mts  (Node 22 strips the types)
import test from 'node:test'
import assert from 'node:assert/strict'
import { heroSlots } from './recapCredit.ts'

const desktop = { id: 'commons:1', credit: 'Desktop Photographer' }
const phone = { id: 'commons:2', credit: 'Phone Photographer' }

test('each breakpoint credits the photo it shows, never the other one', () => {
  const slots = heroSlots(desktop, phone)
  assert.equal(slots.desktop?.credit, 'Desktop Photographer')
  assert.equal(slots.phone?.credit, 'Phone Photographer')
})

test('a phone slot with no photo shows the graphic and no credit, even when desktop has one', () => {
  assert.deepEqual(heroSlots(desktop, null), { desktop, phone: null })
})

test('a photo that failed to load loses its credit at that breakpoint only', () => {
  assert.deepEqual(heroSlots(desktop, phone, new Set(['commons:2'])), { desktop, phone: null })
})
