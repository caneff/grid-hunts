import assert from 'node:assert/strict'
import test from 'node:test'
import { fakeStorage } from './fake_storage.mjs'
import { openStore } from './settings.mjs'

test('a fresh store holds the defaults', () => {
  const store = openStore(fakeStorage())
  assert.equal(store.get('cap'), 50)
  assert.equal(store.get('seconds'), 20)
  assert.equal(store.get('tab'), 'solve')
  assert.equal(store.get('folded'), false)
  assert.equal(store.get('docked'), false)
  assert.equal(store.get('place'), null)
  assert.deepEqual(store.get('genres'), {})
})

test('what one page sets the next page reads', () => {
  const storage = fakeStorage()
  const first = openStore(storage)
  const set = { cap: 7, seconds: 2.5, tab: 'log', folded: true, docked: true, place: { left: 10, top: 20 }, genres: { 'a puzzle': 'g' } }
  for (const [key, value] of Object.entries(set)) first.set(key, value)
  const second = openStore(storage)
  for (const [key, value] of Object.entries(set)) assert.deepEqual(second.get(key), value, key)
})

test('a saved key the settings no longer define does not break loading them', () => {
  const store = openStore(fakeStorage({ 'penpa-bridge': JSON.stringify({ cap: 7, tipDrag: false }) }))
  assert.equal(store.get('cap'), 7)
  assert.equal(store.get('seconds'), 20)
})

test('a stored text that is no settings gives the defaults', () => {
  for (const text of ['{', 'null', '7']) {
    assert.equal(openStore(fakeStorage({ 'penpa-bridge': text })).get('cap'), 50, text)
  }
})
