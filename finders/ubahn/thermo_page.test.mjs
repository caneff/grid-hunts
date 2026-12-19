// The U-Bahn genre's page module (thermo_page.mjs): what it reads from a fake
// `pu` and which marks an answer draws.
import assert from 'node:assert/strict'
import test from 'node:test'
import { fakePu } from '../penpa_bridge/fake_pu.mjs'
import { answer, maxValue, preview, read } from './thermo_page.mjs'

test('the board is the size, both layers\' thermometers and the givens', () => {
  const pu = fakePu({
    number: { 98: ['2', 1, '1'], 99: ['0-2', 8, '5'] },
    thermo: [[98, 99], 0, []],
    answerThermo: [[100, 101]]
  })
  const board = read(pu, (value) => value[1] === 8)
  assert.deepEqual(board, {
    nx: 12,
    ny: 12,
    nx0: 16,
    thermo: [[98, 99], [100, 101]],
    number: { 98: ['2', 1, '1'] }
  })
  board.thermo[0].push(1)
  assert.equal(pu.pu_q.thermo[0].length, 2, 'the board is a copy')
})

test('a value can reach the longer side of the grid, past the four strips', () => {
  assert.equal(maxValue(fakePu()), 8)
  assert.equal(maxValue(fakePu({ nx: 10, ny: 14 })), 10)
})

test('an answer draws the forced numbers, edges and candidate values', () => {
  const drawn = answer({
    forced_numbers: { 98: 2, 99: 3 },
    forced_edges: [[102, 103]],
    possible: { 98: [2], 100: [0, 1] }
  })
  assert.deepEqual(drawn, { numbers: { 98: [2], 99: [3], 100: [0, 1] }, lines: [[102, 103]] })
})

test('a run cut short draws what it found, several values over one forced', () => {
  const drawn = answer({ forced_numbers: { 98: 2 }, forced_edges: [], possible: { 98: [2, 3], 99: [1] } })
  assert.deepEqual(drawn.numbers, { 98: [2, 3], 99: [1] })
})

test('an answer with no network draws nothing', () => {
  assert.deepEqual(answer({ status: 'infeasible', clash: [] }), { numbers: {}, lines: [] })
})

test('a show-one answer previews its edges', () => {
  assert.deepEqual(preview({ edges: [[102, 103]] }), [[102, 103]])
  assert.deepEqual(preview({ status: 'infeasible' }), [])
})
