// What the card's buttons do, and what it says about each. view.mjs draws the
// card.
import { clearMarks, clearPreview, drawPreview, isMark, readMarks, solveLink, writeAnswer } from './marks.mjs'

// The receiver's actions, by the name of their button.
export const ACTIONS = { find_all: 'Find all + candidates', check: 'Check', show_one: 'Show one network' }

const marksUsed = (cells, lines) => cells || lines ? `${cells} cells, ${lines} lines` : 'none'

// The verdict of an answer with a network: the headline and its lines.
const verdicts = {
  find_all (r) {
    const plus = r.count_status === 'exact' ? '' : '+'
    const lines = [{
      exact: 'every network found',
      capped: `stopped at the cap of ${r.cap}`,
      timeout: 'stopped at the time limit',
      stopped: 'stopped by Stop'
    }[r.count_status]]
    // Stop came after the count.
    if (r.stopped && r.count_status !== 'stopped') lines.push('stopped by Stop')
    const why = r.stopped ? ',' : ' by the time limit,'
    if (r.count === 1 && !plus) lines.push('unique!')
    lines.push(`forced numbers: ${Object.keys(r.forced_numbers).length}, forced edges: ${r.forced_edges.length}`)
    if (!r.forced_complete) lines.push(`forced: cut short${why} may be wrong (clear the marks to redo)`)
    if (!r.possible_complete) lines.push(`candidates: cut short${why} may be too narrow (clear the marks to redo)`)
    return [`${r.count}${plus} network${r.count === 1 && !plus ? '' : 's'}`, lines]
  },
  check (r) {
    if (r.count > 1) return ['Not unique', ['2 or more networks']]
    if (r.count_status === 'exact') return ['Unique', ['exactly one network']]
    const cut = r.stopped ? 'stopped' : 'the time limit came'
    return ['No answer yet', [`one network found, ${cut} before a second was ruled out`]]
  },
  show_one: () => ['One network', ['drawn in grey, not held; the next action or Clear marks removes it']]
}

// An answer as the card shows it: the headline in large and the lines under it.
export function report (r, action = 'find_all', summary = () => '') {
  const marks = marksUsed(r.marks, r.mark_lines)
  const tail = [[summary(r), `${r.seconds}s`].filter(Boolean).join(', '), ...r.warnings]
  if (marks !== 'none') tail.unshift(`based on the light-blue marks (${marks})`)
  const show = (headline, lines) => ({ headline, lines: [...lines, ...tail], marks, seconds: r.seconds })
  if (r.status === 'infeasible') {
    // No `clash` at all: the run naming it was cut.
    if (!r.clash) return show('No network', [`what clashes was not named: ${r.stopped ? 'stopped' : 'the time limit came'} first`])
    const clash = r.clash.length ? r.clash.map((c) => `  ${c}`) : ['  (the rules alone)']
    return show('No network', ['These clash:', ...clash])
  }
  if (r.status !== 'found') return show('No answer yet', [r.stopped ? 'stopped before any network was found' : 'no network found before the time limit'])
  return show(...verdicts[action](r))
}

// "Clear marks": the light-blue marks as one undo step, and the grey preview.
export function clear (pu) {
  clearPreview(pu)
  const { cells, lines } = clearMarks(pu)
  pu.redraw()
  return { headline: 'Marks cleared', lines: [`removed: ${cells} cells, ${lines} lines`] }
}

// The network of a unique answer, or nothing: what a solve link can carry.
function uniqueNetwork (result, action, genre) {
  if (action === 'show_one' || result.status !== 'found') return
  if (result.count !== 1 || result.count_status !== 'exact') return
  // No edges, as from a receiver still on older code: no answer to carry.
  const edges = genre.preview(result)
  if (edges.length) return edges
}

// "Solve link": the link for the board `solved` answered, or why there is none.
export function linkFor ({ getPu, genre, solved, boxes }) {
  const pu = getPu()
  if (pu !== solved.pu || JSON.stringify(genre.read(pu, isMark)) !== solved.puzzle) {
    return { refused: 'the board changed since that answer: Clear marks, then Check again' }
  }
  return { link: solveLink(pu, solved.edges, boxes) }
}

// "Stop": the receiver cuts the solve in hand, whose run then answers what it
// found.
export async function stop ({ base, fetch }) {
  const response = await fetch(new URL('stop', base), { method: 'POST' })
  if (!response.ok) throw new Error(`the receiver answered ${response.status}`)
}

export async function ping ({ base, fetch }) {
  try {
    return (await fetch(new URL('ping', base))).ok
  } catch {
    return false
  }
}

// Ping until the receiver answers, `pause()` between tries.
export async function waitForServer ({ base, fetch, pause }) {
  while (!await ping({ base, fetch })) await pause()
}

// One button's run: post the board with the settings' limits, draw the answer,
// return the run for the card and its log. With `clearFirst`, find all and
// check start from the puzzle alone, and the marks' removal and the answer are
// one undo step.
export async function send ({ action, getPu, genre, name, base, fetch, limits: { cap, seconds }, clearFirst }) {
  const started = Date.now()
  const pu = getPu()
  const size = `${pu.nx}x${pu.ny}`
  const max = genre.maxValue(pu)
  clearPreview(pu)
  const cleared = clearFirst && action !== 'show_one' ? clearMarks(pu) : undefined
  pu.redraw()
  const board = { ...genre.read(pu, isMark), ...readMarks(pu, max) }
  // A mark whose text reads as no values constrains nothing: say so, and leave
  // the setter's text where it is.
  const unread = Object.keys(board.marks).filter((key) => board.marks[key].length === 0)
  for (const key of unread) delete board.marks[key]
  const undo = cleared?.cells || cleared?.lines ? 'the light-blue marks were cleared first: undo restores them' : undefined
  const unanswered = (headline, line) => ({
    action: ACTIONS[action],
    headline,
    lines: undo ? [line, undo] : [line],
    marks: marksUsed(Object.keys(board.marks).length, board.mark_lines.length),
    seconds: (Date.now() - started) / 1000
  })
  let result
  try {
    const response = await fetch(new URL('solve', base), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ genre: name, action, board, cap, seconds })
    })
    result = await response.json()
  } catch (error) {
    const down = !await ping({ base, fetch })
    return { ...unanswered('Error', `no answer from ${base} (is the solver running?): ${error.message}`), down, undo }
  }
  if (result.error) return unanswered('Error', `error: ${result.error}`)
  if (getPu() !== pu || `${pu.nx}x${pu.ny}` !== size) {
    return unanswered('Nothing written', 'the board changed during the solve: nothing written')
  }
  if (action === 'find_all') writeAnswer(pu, genre.answer(result), max, cleared?.group, unread)
  if (action === 'show_one' && result.status === 'found') drawPreview(pu, genre.preview(result))
  pu.redraw()
  const answered = report(result, action, genre.summary)
  const edges = uniqueNetwork(result, action, genre)
  // Unique only with the marks held: a link leaves them out.
  if (edges && (Object.keys(board.marks).length || board.mark_lines.length)) {
    answered.lines.push('no solve link: this answer rests on the light-blue marks, which a link leaves out (Clear marks, then Check)')
  } else if (edges) {
    answered.solved = { pu, edges, puzzle: JSON.stringify(genre.read(pu, isMark)) }
  }
  if (unread.length) answered.lines.push(`light-blue marks not read, so ignored and left as they are: ${unread.length}`)
  return { action: ACTIONS[action], ...answered }
}
