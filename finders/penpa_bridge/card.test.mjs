// The card's one send (card.mjs): the request it posts, what it writes and
// what it says, with a fake `fetch` and a fake `pu`.
import assert from 'node:assert/strict'
import test from 'node:test'
import * as genre from '../ubahn/thermo_page.mjs'
import { describe, findAll } from './card.mjs'
import { fakePu } from './fake_pu.mjs'

const found = {
  status: 'found',
  count: 1,
  count_status: 'exact',
  cap: 50,
  seconds: 0.1,
  thermos: 1,
  givens: 1,
  marks: 0,
  mark_lines: 0,
  warnings: [],
  forced_numbers: { 98: 2 },
  forced_edges: [[102, 103]],
  forced_complete: true,
  possible: { 98: [2] },
  possible_complete: true
}

function send (pu, reply, { onFetch = () => {}, getPu = () => pu } = {}) {
  const sent = []
  const fetch = async (url, options) => {
    sent.push({ url: String(url), body: JSON.parse(options.body) })
    onFetch()
    return { ok: !reply.error, status: 200, json: async () => reply }
  }
  return findAll({ getPu, genre, name: 'ubahn-slow-thermo', base: 'http://localhost:1/', fetch })
    .then((text) => ({ text, sent }))
}

test('find all posts the board with its marks and writes the answer', async () => {
  const pu = fakePu({ number: { 99: ['01', 8, '5'] }, line: { '104,105': 9 } })
  const { text, sent } = await send(pu, found)
  assert.equal(sent[0].url, 'http://localhost:1/solve')
  assert.deepEqual(sent[0].body, {
    genre: 'ubahn-slow-thermo',
    action: 'find_all',
    board: { nx: 12, ny: 12, nx0: 16, thermo: [], number: {}, marks: { 99: [0, 1] }, mark_lines: [[104, 105]] }
  })
  assert.deepEqual(pu.pu_q.number[98], ['2', 8, '1'])
  assert.equal(pu.pu_q.line['102,103'], 9)
  assert.equal(pu.redraws, 1)
  assert.match(text, /^networks: 1 \(every network found\)/)
})

test('a refusal is shown and nothing is written', async () => {
  const pu = fakePu()
  const { text } = await send(pu, { error: 'unknown genre' })
  assert.equal(text, 'error: unknown genre')
  assert.equal(pu.history.length, 0)
})

test('a receiver that is not there is said so', async () => {
  const pu = fakePu()
  const fetch = async () => { throw new TypeError('Failed to fetch') }
  const text = await findAll({ getPu: () => pu, genre, name: 'g', base: 'http://localhost:1/', fetch })
  assert.match(text, /no answer from http:\/\/localhost:1\//)
})

test('an answer for a board that was replaced is not written', async () => {
  const sent = fakePu()
  let current = sent
  const { text } = await send(sent, found, { getPu: () => current, onFetch: () => { current = fakePu() } })
  assert.match(text, /board changed/)
  assert.equal(sent.history.length, 0)
  assert.equal(current.history.length, 0)
})

test('a cut-short answer says so', () => {
  assert.match(describe({ ...found, forced_complete: false }), /forced: cut short .* may be wrong/)
  assert.match(describe({ ...found, possible_complete: false }), /candidates: cut short .* may be too narrow/)
  assert.match(describe({ ...found, count: 7, count_status: 'timeout' }), /networks: 7\+ \(stopped at the time limit\)/)
  assert.doesNotMatch(describe(found), /cut short/)
})

test('the verdict names the marks it rests on and the clash it found', () => {
  assert.match(describe({ ...found, marks: 3 }), /based on the light-blue marks/)
  const clash = describe({ ...found, status: 'infeasible', count: 0, clash: ['given r1 turn = 2'] })
  assert.match(clash, /^no network. These clash:\n {2}given r1 turn = 2/)
})
