// The light-blue marks (marks.mjs): the text of a mark, reading them back,
// and writing an answer into a fake `pu`.
import assert from 'node:assert/strict'
import test from 'node:test'
import { fakePu } from './fake_pu.mjs'
import { markText, markValues, readMarks, writeAnswer, drawPreview } from './marks.mjs'

test('below 10, a mark has no commas and a run of three or more is a-b', () => {
  assert.equal(markText([2], 8), '2')
  assert.equal(markText([3, 4], 8), '34')
  assert.equal(markText([0, 1, 2, 3, 4], 8), '0-4')
  assert.equal(markText([1, 2, 3], 8), '1-3')
  assert.equal(markText([0, 2, 4, 6], 8), '0246')
  assert.equal(markText([0, 1, 3], 9), '013')
})

test('where a value can reach 10, lists use commas and runs stay a-b', () => {
  assert.equal(markText([2], 10), '2')
  assert.equal(markText([3, 4], 10), '3,4')
  assert.equal(markText([1, 2], 12), '1,2')
  assert.equal(markText([12], 12), '12')
  assert.equal(markText([0, 2, 10], 12), '0,2,10')
  assert.equal(markText([8, 9, 10, 11], 12), '8-11')
})

test('a mark is read back as its board writes it', () => {
  assert.deepEqual(markValues('0246', 8), [0, 2, 4, 6])
  assert.deepEqual(markValues('0-4', 8), [0, 1, 2, 3, 4])
  assert.deepEqual(markValues('12', 8), [1, 2])
  assert.deepEqual(markValues('12', 12), [12])
  assert.deepEqual(markValues('1,2', 12), [1, 2])
  assert.deepEqual(markValues('8-11', 12), [8, 9, 10, 11])
  assert.deepEqual(markValues('?', 8), [])
})

test('only the light-blue numbers and lines of the Problem layer are marks', () => {
  const pu = fakePu({
    number: { 98: ['0-2', 8, '5'], 99: ['3', 1, '1'] },
    line: { '102,103': 9, '103,104': 3 }
  })
  pu.pu_a.number[100] = ['4', 8, '1']
  assert.deepEqual(readMarks(pu, 8), { marks: { 98: [0, 1, 2] }, mark_lines: [[102, 103]] })
})

test('an answer is one undo group in the Problem layer', () => {
  const pu = fakePu({ number: { 98: ['0-4', 8, '5'] } })
  writeAnswer(pu, { numbers: { 98: [2], 99: [0, 1] }, lines: [[102, 103]] }, 8)
  assert.deepEqual(pu.pu_q.number, { 98: ['2', 8, '1'], 99: ['01', 8, '5'] })
  assert.deepEqual(pu.pu_q.line, { '102,103': 9 })
  assert.equal(pu.mode.qa, 'pu_a', 'the layer the setter was in comes back')
  assert.deepEqual(pu.history.map((h) => [h.layer, h.group]), [['pu_q', 1], ['pu_q', 1], ['pu_q', 1]])
  pu.undoGroup()
  assert.deepEqual(pu.pu_q.number, { 98: ['0-4', 8, '5'] })
  assert.deepEqual(pu.pu_q.line, {})
})

test('an answer overwrites only the cells it settles', () => {
  const given = ['3', 1, '1']
  const pu = fakePu({ number: { 98: ['01', 8, '5'], 99: given, 100: ['2', 8, '1'] }, line: { '102,103': 3 } })
  writeAnswer(pu, { numbers: { 99: [0], 100: [2] }, lines: [[102, 103]] }, 8)
  assert.deepEqual(pu.pu_q.number[98], ['01', 8, '5'], 'a cell the answer leaves out keeps its mark')
  assert.deepEqual(pu.pu_q.number[99], given, 'a given is never written over')
  assert.deepEqual(pu.pu_q.line, { '102,103': 3 }, "a line already there is the setter's")
  assert.equal(pu.history.length, 0, 'and a mark already right is not written again')
})

test('a saved puzzle never carries the preview, and the page keeps showing it', () => {
  const pu = { pu_q: { line: { '1,2': 2 } }, maketext () { return JSON.stringify(this.pu_q.line) } }
  drawPreview(pu, [[3, 4]])
  assert.equal(pu.maketext(), '{"1,2":2}')
  assert.deepEqual(pu.pu_q.line, { '1,2': 2, '3,4': 5 })
})
