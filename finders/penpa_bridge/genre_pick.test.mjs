// Which genre the card solves (genre_pick.mjs): the title's, or the one
// chosen for this puzzle.
import assert from 'node:assert/strict'
import test from 'node:test'
import * as ubahn from '../ubahn/thermo_page.mjs'
import { fakeStorage } from './fake_storage.mjs'
import { genrePicker } from './genre_pick.mjs'
import { openStore } from './settings.mjs'

const genres = { ubahn, other: { matchesTitle: (title) => title.includes('Other') } }
const picker = (storage = fakeStorage()) => genrePicker(openStore(storage), genres)

test('the title picks the genre, and a title naming none picks none', () => {
  const { pick } = picker()
  assert.equal(pick('Slow U-Bahn #3', {}), 'ubahn')
  assert.equal(pick('u-bahn', {}), 'ubahn')
  assert.equal(pick('An Other one', {}), 'other')
  assert.equal(pick('Sudoku', {}), '')
  assert.equal(pick('', {}), '')
  assert.equal(pick('constructor', {}), '')
})

test('a choice is kept per puzzle title, over the title rule and a reload', () => {
  const storage = fakeStorage()
  const { choose } = picker(storage)
  choose('other', 'Slow U-Bahn', {})
  choose('ubahn', 'Sudoku', {})
  choose('', 'A U-Bahn', {})
  const { pick } = picker(storage)
  assert.equal(pick('Slow U-Bahn', {}), 'other')
  assert.equal(pick('Sudoku', {}), 'ubahn')
  assert.equal(pick('A U-Bahn', {}), '')
  assert.equal(pick('Another U-Bahn', {}), 'ubahn')
})

test('an untitled puzzle keeps its choice only while it is the one on the page', () => {
  const storage = fakeStorage()
  const { choose, pick } = picker(storage)
  const pu = {}
  choose('ubahn', '', pu)
  assert.equal(pick('', pu), 'ubahn')
  assert.equal(pick('', {}), '')
  assert.equal(picker(storage).pick('', pu), '')
})

test('a kept genre that is gone falls back to the title', () => {
  const storage = fakeStorage()
  picker(storage).choose('gone', 'U-Bahn', {})
  assert.equal(picker(storage).pick('U-Bahn', {}), 'ubahn')
})
