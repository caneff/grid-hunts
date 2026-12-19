// The card's one send, "find all", and what the card says about it. view.mjs
// draws the card.
import { isMark, readMarks, writeAnswer } from './marks.mjs'

const FIND_ALL = 'Find all + candidates'

const marksUsed = (cells, lines) => cells || lines ? `${cells} cells, ${lines} lines` : 'none'

// An answer as the card shows it: the headline in large and the lines under it.
export function report (r) {
  const marks = marksUsed(r.marks, r.mark_lines)
  const tail = [`thermos: ${r.thermos}, givens: ${r.givens}, ${r.seconds}s`, ...r.warnings]
  if (marks !== 'none') tail.unshift(`based on the light-blue marks (${marks})`)
  const show = (headline, lines) => ({ headline, lines: [...lines, ...tail], marks, seconds: r.seconds })
  if (r.status === 'infeasible') {
    const clash = r.clash?.length ? r.clash.map((c) => `  ${c}`) : ['  (the rules alone)']
    return show('No network', ['These clash:', ...clash])
  }
  if (r.status !== 'found') return show('No answer yet', ['no network found before the time limit'])
  const plus = r.count_status === 'exact' ? '' : '+'
  const why = {
    exact: 'every network found',
    capped: `stopped at the cap of ${r.cap}`,
    timeout: 'stopped at the time limit'
  }[r.count_status]
  const lines = [`networks: ${r.count}${plus} (${why})`]
  if (r.count === 1 && !plus) lines.push('unique!')
  lines.push(`forced numbers: ${Object.keys(r.forced_numbers).length}, forced edges: ${r.forced_edges.length}`)
  if (!r.forced_complete) lines.push('forced: cut short by the time limit, may be wrong (clear the marks to redo)')
  if (!r.possible_complete) lines.push('candidates: cut short by the time limit, may be too narrow (clear the marks to redo)')
  return show(`${r.count}${plus} network${r.count === 1 && !plus ? '' : 's'}`, lines)
}

// One "find all": post the board with the settings' limits, write the answer,
// return the run for the card and its log.
export async function findAll ({ getPu, genre, name, base, fetch, limits: { cap, seconds } }) {
  const started = Date.now()
  const pu = getPu()
  const size = `${pu.nx}x${pu.ny}`
  const max = genre.maxValue(pu)
  const board = { ...genre.read(pu, isMark), ...readMarks(pu, max) }
  const unanswered = (headline, line) => ({
    action: FIND_ALL,
    headline,
    lines: [line],
    marks: marksUsed(Object.keys(board.marks).length, board.mark_lines.length),
    seconds: (Date.now() - started) / 1000
  })
  let result
  try {
    const response = await fetch(new URL('solve', base), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ genre: name, action: 'find_all', board, cap, seconds })
    })
    result = await response.json()
  } catch (error) {
    return unanswered('Error', `no answer from ${base} (is the solver running?): ${error.message}`)
  }
  if (result.error) return unanswered('Error', `error: ${result.error}`)
  if (getPu() !== pu || `${pu.nx}x${pu.ny}` !== size) {
    return unanswered('Nothing written', 'the board changed during the solve: nothing written')
  }
  writeAnswer(pu, genre.answer(result), max)
  pu.redraw()
  return { action: FIND_ALL, ...report(result) }
}
