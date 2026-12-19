// The card's one send (card.mjs): the request it posts, what it writes and
// what it says, with a fake `fetch` and a fake `pu`.
import assert from 'node:assert/strict'
import test from 'node:test'
import * as genre from '../ubahn/thermo_page.mjs'
import { findAll, report } from './card.mjs'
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

const limits = { cap: 7, seconds: 2.5 }

function send (pu, reply, { onFetch = () => {}, getPu = () => pu } = {}) {
  const sent = []
  const fetch = async (url, options) => {
    sent.push({ url: String(url), body: JSON.parse(options.body) })
    onFetch()
    return { ok: !reply.error, status: 200, json: async () => reply }
  }
  return findAll({ getPu, genre, name: 'ubahn-slow-thermo', base: 'http://localhost:1/', fetch, limits })
    .then((run) => ({ run, sent }))
}

const text = (run) => [run.headline, ...run.lines].join('\n')

test('find all posts the board with its marks and limits and writes the answer', async () => {
  const pu = fakePu({ number: { 99: ['01', 8, '5'] }, line: { '104,105': 9 } })
  const { run, sent } = await send(pu, { ...found, marks: 1, mark_lines: 1 })
  assert.equal(sent[0].url, 'http://localhost:1/solve')
  assert.deepEqual(sent[0].body, {
    genre: 'ubahn-slow-thermo',
    action: 'find_all',
    board: { nx: 12, ny: 12, nx0: 16, thermo: [], number: {}, marks: { 99: [0, 1] }, mark_lines: [[104, 105]] },
    cap: 7,
    seconds: 2.5
  })
  assert.deepEqual(pu.pu_q.number[98], ['2', 8, '1'])
  assert.equal(pu.pu_q.line['102,103'], 9)
  assert.equal(pu.redraws, 1)
  assert.equal(run.action, 'Find all + candidates')
  assert.equal(run.headline, '1 network')
  assert.equal(run.seconds, 0.1)
  assert.equal(run.marks, '1 cells, 1 lines')
})

test('a refusal is shown and nothing is written', async () => {
  const pu = fakePu()
  const { run } = await send(pu, { error: 'unknown genre' })
  assert.equal(text(run), 'Error\nerror: unknown genre')
  assert.equal(run.marks, 'none')
  assert.equal(pu.history.length, 0)
})

test('a receiver that is not there is said so', async () => {
  const fetch = async () => { throw new TypeError('Failed to fetch') }
  const run = await findAll({ getPu: () => fakePu(), genre, name: 'g', base: 'http://localhost:1/', fetch, limits })
  assert.match(text(run), /no answer from http:\/\/localhost:1\//)
  assert.equal(typeof run.seconds, 'number')
})

test('an answer for a board that was replaced is not written', async () => {
  const sent = fakePu()
  let current = sent
  const { run } = await send(sent, found, { getPu: () => current, onFetch: () => { current = fakePu() } })
  assert.match(text(run), /board changed/)
  assert.equal(sent.history.length, 0)
  assert.equal(current.history.length, 0)
})

test('the verdict counts the networks and says why the count stopped', () => {
  assert.equal(report(found).headline, '1 network')
  assert.match(text(report(found)), /networks: 1 \(every network found\)\nunique!\nforced numbers: 1, forced edges: 1/)
  const capped = report({ ...found, count: 7, cap: 7, count_status: 'capped' })
  assert.equal(capped.headline, '7+ networks')
  assert.match(text(capped), /networks: 7\+ \(stopped at the cap of 7\)/)
  assert.match(text(report({ ...found, count: 7, count_status: 'timeout' })), /7\+ \(stopped at the time limit\)/)
  assert.doesNotMatch(text(report(found)), /cut short/)
})

test('a cut-short answer says so', () => {
  assert.match(text(report({ ...found, forced_complete: false })), /forced: cut short .* may be wrong/)
  assert.match(text(report({ ...found, possible_complete: false })), /candidates: cut short .* may be too narrow/)
  assert.equal(report({ ...found, status: 'timeout', count: 0 }).headline, 'No answer yet')
})

test('the verdict names the marks it rests on and the clash it found', () => {
  assert.match(text(report({ ...found, marks: 3, mark_lines: 2 })), /based on the light-blue marks \(3 cells, 2 lines\)/)
  assert.doesNotMatch(text(report(found)), /light-blue/)
  const clash = report({ ...found, status: 'infeasible', count: 0, clash: ['given r1 turn = 2'] })
  assert.equal(clash.headline, 'No network')
  assert.match(text(clash), /These clash:\n {2}given r1 turn = 2/)
})
