// The thermometer tip-drag aid (tipdrag.mjs) on a fake `pu`.
import assert from 'node:assert/strict'
import test from 'node:test'
import { patchTipDrag } from './tipdrag.mjs'

function fakeThermoPu (thermo, colours) {
  return {
    mode: { qa: 'pu_q' },
    pu_q: { thermo: structuredClone(thermo) },
    pu_q_col: { thermo: colours && [...colours] },
    recorded: [],
    pressed: [],
    record (arr, i) { this.recorded.push([arr, i]) },
    re_specialdown (num) { this.pressed.push(num) }
  }
}

test('a press on a tip picks that thermometer up as the last one', () => {
  const pu = fakeThermoPu([[1, 2, 3], [7, 8]], ['red', 'blue'])
  patchTipDrag(pu, () => true)
  pu.re_specialdown(3, 'thermo')
  assert.deepEqual(pu.pu_q.thermo, [[7, 8], [1, 2, 3]])
  assert.deepEqual(pu.pu_q_col.thermo, ['blue', 'red'])
  assert.deepEqual(pu.recorded, [['thermo', 0], ['thermo', 1]])
  assert.equal(pu.drawing, true)
  assert.equal(pu.last, 3)
  assert.deepEqual(pu.pressed, [], 'no new thermometer is started')
})

test('a press anywhere else, or on another tool, is Penpa+\'s own', () => {
  const pu = fakeThermoPu([[1, 2, 3], [9]])
  patchTipDrag(pu, () => true)
  for (const num of [1, 2, 9]) pu.re_specialdown(num, 'thermo')
  pu.re_specialdown(3, 'arrows')
  assert.deepEqual(pu.pressed, [1, 2, 9, 3])
  assert.equal(pu.recorded.length, 0)
})

test('with the setting off a press on a tip is Penpa+\'s own, and on again it is not', () => {
  const pu = fakeThermoPu([[1, 2]])
  let on = false
  patchTipDrag(pu, () => on)
  patchTipDrag(pu, () => on)
  pu.re_specialdown(2, 'thermo')
  assert.deepEqual(pu.pressed, [2])
  on = true
  pu.re_specialdown(2, 'thermo')
  assert.deepEqual(pu.pressed, [2])
})

test('a page with no puzzle yet is left alone', () => {
  assert.doesNotThrow(() => patchTipDrag(undefined, () => true))
})

test('a fork with its own tip pick-up is not patched', () => {
  const pu = fakeThermoPu([[1, 2]])
  pu.re_specialpickup = () => -1
  const own = pu.re_specialdown
  patchTipDrag(pu, () => true)
  assert.equal(pu.re_specialdown, own)
})
