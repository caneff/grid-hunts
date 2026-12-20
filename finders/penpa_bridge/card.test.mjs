// The card's one send (card.mjs): the request it posts, what it writes and
// what it says, with a fake `fetch` and a fake `pu`.
import assert from 'node:assert/strict'
import test from 'node:test'
import * as genre from '../ubahn/thermo_page.mjs'
import { clear, linkFor, ping, report, send, stop, waitForServer } from './card.mjs'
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

function press (pu, reply, { action = 'find_all', clearFirst, onFetch = () => {}, getPu = () => pu } = {}) {
  const sent = []
  const fetch = async (url, options) => {
    sent.push({ url: String(url), body: JSON.parse(options.body) })
    onFetch()
    return { ok: !reply.error, status: 200, json: async () => reply }
  }
  return send({ action, clearFirst, getPu, genre, name: 'ubahn-slow-thermo', base: 'http://localhost:1/', fetch, limits })
    .then((run) => ({ run, sent }))
}

const text = (run) => [run.headline, ...run.lines].join('\n')

test('find all posts the board with its marks and limits and writes the answer', async () => {
  const pu = fakePu({ number: { 99: ['01', 8, '5'] }, line: { '104,105': 9 } })
  const { run, sent } = await press(pu, { ...found, marks: 1, mark_lines: 1 })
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
  assert.equal(pu.redraws, 2)
  assert.equal(run.action, 'Find all + candidates')
  assert.equal(run.headline, '1 network')
  assert.equal(run.seconds, 0.1)
  assert.equal(run.marks, '1 cells, 1 lines')
})

test('a refusal is shown and nothing is written', async () => {
  const pu = fakePu()
  const { run } = await press(pu, { error: 'unknown genre' })
  assert.equal(text(run), 'Error\nerror: unknown genre')
  assert.equal(run.marks, 'none')
  assert.equal(pu.history.length, 0)
})

test('a receiver that is not there is said so', async () => {
  const fetch = async () => { throw new TypeError('Failed to fetch') }
  const run = await send({ action: 'find_all', getPu: () => fakePu(), genre, name: 'g', base: 'http://localhost:1/', fetch, limits })
  assert.match(text(run), /no answer from http:\/\/localhost:1\//)
  assert.equal(typeof run.seconds, 'number')
})

test('an answer for a board that was replaced is not written', async () => {
  const sent = fakePu()
  let current = sent
  const { run } = await press(sent, found, { getPu: () => current, onFetch: () => { current = fakePu() } })
  assert.match(text(run), /board changed/)
  assert.equal(sent.history.length, 0)
  assert.equal(current.history.length, 0)
})

test('the verdict counts the networks and says why the count stopped', () => {
  assert.equal(report(found).headline, '1 network')
  assert.match(text(report(found)), /^1 network\nevery network found\nunique!\nforced numbers: 1, forced edges: 1/)
  const capped = report({ ...found, count: 7, cap: 7, count_status: 'capped' })
  assert.equal(capped.headline, '7+ networks')
  assert.match(text(capped), /^7\+ networks\nstopped at the cap of 7\n/)
  assert.match(text(report({ ...found, count: 7, count_status: 'timeout' })), /^7\+ networks\nstopped at the time limit\n/)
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

const marked = () => fakePu({ number: { 99: ['01', 8, '5'], 100: ['3', 1, '1'] }, line: { '104,105': 9, '105,106': 3 } })

test('check writes nothing and reads unique, not unique or no network', async () => {
  const pu = marked()
  const before = structuredClone(pu.pu_q)
  const { run: unique, sent } = await press(pu, found, { action: 'check' })
  assert.equal(sent[0].body.action, 'check')
  assert.equal(unique.action, 'Check')
  assert.equal(unique.headline, 'Unique')
  assert.deepEqual(pu.pu_q, before)
  assert.equal(pu.history.length, 0)
  assert.equal(report({ ...found, count: 2, count_status: 'capped' }, 'check').headline, 'Not unique')
  assert.equal(report({ ...found, count_status: 'timeout' }, 'check').headline, 'No answer yet')
  const clash = report({ ...found, status: 'infeasible', count: 0, clash: ['given r1 turn = 2'] }, 'check')
  assert.equal(clash.headline, 'No network')
  assert.match(text(clash), /given r1 turn = 2/)
})

test('show one draws grey outside the undo history, never sends it, and the next action removes it', async () => {
  const pu = marked()
  const edges = [[102, 103], [104, 105], [105, 106]]
  const { run: shown, sent } = await press(pu, { ...found, edges }, { action: 'show_one', clearFirst: true })
  assert.equal(sent[0].body.action, 'show_one')
  assert.equal(shown.headline, 'One network')
  assert.deepEqual(pu.pu_q.line, { '102,103': 5, '104,105': 9, '105,106': 3 }, 'only edges with no line, marks kept')
  assert.equal(pu.history.length, 0)
  const next = await press(pu, found, { action: 'check' })
  assert.deepEqual(next.sent[0].body.board.mark_lines, [[104, 105]])
  assert.deepEqual(pu.pu_q.line, { '104,105': 9, '105,106': 3 })
})

test('a grey line the setter drew is not the preview', async () => {
  const pu = fakePu({ line: { '110,111': 5 } })
  await press(pu, { ...found, edges: [[102, 103], [103, 104]] }, { action: 'show_one' })
  pu.pu_q.line['103,104'] = 3 // and a previewed edge they redrew
  clear(pu)
  assert.deepEqual(pu.pu_q.line, { '110,111': 5, '103,104': 3 })
})

test('clear removes every light-blue mark as one undo step, and the preview', async () => {
  const pu = marked()
  await press(pu, { ...found, edges: [[102, 103]] }, { action: 'show_one' })
  const said = clear(pu)
  assert.deepEqual(said.lines, ['removed: 1 cells, 1 lines'])
  assert.deepEqual(pu.pu_q.number, { 100: ['3', 1, '1'] })
  assert.deepEqual(pu.pu_q.line, { '105,106': 3 })
  pu.undoGroup()
  assert.deepEqual(pu.pu_q, marked().pu_q)
})

test('clear marks first sends the puzzle alone, in one undo step with the answer', async () => {
  const pu = marked()
  const { sent } = await press(pu, found, { clearFirst: true })
  assert.deepEqual([sent[0].body.board.marks, sent[0].body.board.mark_lines], [{}, []])
  assert.deepEqual(pu.pu_q.line, { '105,106': 3, '102,103': 9 })
  pu.undoGroup()
  assert.deepEqual(pu.pu_q, marked().pu_q)
})

test('check with clear marks first removes them, and a failed run says so', async () => {
  const pu = marked()
  const { run: said, sent } = await press(pu, { error: 'no' }, { action: 'check', clearFirst: true })
  assert.deepEqual(sent[0].body.board.mark_lines, [])
  assert.match(text(said), /cleared first: undo restores them/)
  pu.undoGroup()
  assert.deepEqual(pu.pu_q, marked().pu_q)
})

test('stop posts to the receiver, and says so when it is not there', async () => {
  const sent = []
  await stop({ base: 'http://localhost:1/', fetch: async (url, options) => sent.push([String(url), options.method]) && { ok: true } })
  assert.deepEqual(sent, [['http://localhost:1/stop', 'POST']])
  await assert.rejects(stop({ base: 'http://localhost:1/', fetch: async () => ({ ok: false, status: 403 }) }), /403/)
})

test('a stopped run says Stop cut it, and not the time limit', () => {
  const cut = { ...found, stopped: true, count: 7, count_status: 'stopped', forced_complete: false, possible_complete: false }
  const said = text(report(cut))
  assert.match(said, /^7\+ networks\nstopped by Stop\n/)
  assert.match(said, /forced: cut short, may be wrong/)
  assert.match(said, /candidates: cut short, may be too narrow/)
  assert.doesNotMatch(said, /time limit/)
  const later = text(report({ ...found, stopped: true, possible_complete: false }))
  assert.match(later, /every network found\nstopped by Stop\n/)
  assert.match(text(report({ ...found, stopped: true, count_status: 'stopped' }, 'check')), /stopped before a second/)
  assert.match(text(report({ ...found, stopped: true, status: 'timeout', count: 0 })), /stopped before any network was found/)
  const clash = { ...found, status: 'infeasible', count: 0 }
  assert.match(text(report({ ...clash, stopped: true })), /not named: stopped first/)
  assert.match(text(report(clash)), /not named: the time limit came first/)
})

test('ping is true only for a receiver that answers', async () => {
  const asked = []
  const answers = (ok) => async (url) => { asked.push(String(url)); return { ok } }
  assert.equal(await ping({ base: 'http://localhost:1/', fetch: answers(true) }), true)
  assert.deepEqual(asked, ['http://localhost:1/ping'])
  assert.equal(await ping({ base: 'http://localhost:1/', fetch: answers(false) }), false)
  assert.equal(await ping({ base: 'http://localhost:1/', fetch: async () => { throw new TypeError('Failed to fetch') } }), false)
})

test('waiting for the receiver retries until it answers', async () => {
  let asked = 0
  let paused = 0
  const fetch = async () => { if (++asked < 4) throw new TypeError('Failed to fetch'); return { ok: true } }
  await waitForServer({ base: 'http://localhost:1/', fetch, pause: async () => { paused++ } })
  assert.deepEqual([asked, paused], [4, 3])
})

test('a run is marked down only when the receiver no longer answers a ping', async () => {
  const run = (fetch, clearFirst) => send({ action: 'find_all', clearFirst, getPu: () => marked(), genre, name: 'g', base: 'http://localhost:1/', fetch, limits })
  const gone = async () => { throw new TypeError('Failed to fetch') }
  assert.equal((await run(gone)).down, true)
  assert.equal((await run(gone)).undo, undefined)
  assert.match((await run(gone, true)).undo, /undo restores them/)
  const up = async (url) => { if (String(url).endsWith('/solve')) throw new TypeError('cut'); return { ok: true } }
  assert.equal((await run(up)).down, false)
})

test('a mark that reads as no values is not sent, not overwritten, and is said', async () => {
  const pu = fakePu({ number: { 99: ['5-2', 8, '1'] } })
  const reply = { status: 'found', count: 1, count_status: 'exact', forced_numbers: { 99: 3 }, forced_edges: [], forced_complete: true, possible: {}, possible_complete: true, warnings: [], seconds: 0.1 }
  const { run, sent } = await press(pu, reply)
  assert.deepEqual(sent[0].body.board.marks, {})
  assert.equal(pu.pu_q.number[99][0], '5-2')
  assert.match(text(run), /light-blue marks not read, so ignored and left as they are: 1/)
})

test('only a unique answer reached without marks can be linked', async () => {
  const unique = { ...found, edges: [[102, 103]] }
  for (const action of ['find_all', 'check']) {
    const { run } = await press(fakePu(), unique, { action })
    assert.deepEqual(run.solved.edges, [[102, 103]], action)
  }
  const none = [
    [{ ...unique, count: 2, count_status: 'exact' }, 'check'],
    [{ ...unique, count_status: 'capped' }, 'find_all'],
    [{ ...unique, status: 'timeout', count: 0 }, 'find_all'],
    [{ error: 'no' }, 'find_all'],
    [unique, 'show_one'],
    [found, 'check'] // a receiver on older code sends no network
  ]
  for (const [reply, action] of none) {
    assert.equal((await press(fakePu(), reply, { action })).run.solved, undefined, `${action} ${JSON.stringify(reply)}`)
  }
  // What was sent decides, not the counts echoed back.
  const { run } = await press(marked(), unique)
  assert.equal(run.solved, undefined)
  assert.match(text(run), /no solve link: .*light-blue marks/)
})

test('a board changed since its answer is not linked', async () => {
  const pu = fakePu({ number: { 99: ['2', 1, '1'] } })
  let wrote = 0
  pu.maketext_solve_solution = () => { wrote++; return 'LINK' }
  const { run } = await press(pu, { ...found, edges: [[102, 103]] })
  const link = () => linkFor({ getPu: () => pu, genre, solved: run.solved, boxes: [] })
  assert.equal(link().link, 'LINK')
  pu.pu_q.number[99] = ['3', 1, '1']
  assert.match(link().refused, /board changed/)
  assert.equal(wrote, 1)
})
