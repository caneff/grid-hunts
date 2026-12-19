// The solver card: one button that sends the board to the local receiver and
// writes the answer onto the puzzle as light-blue marks.
import { isMark, readMarks, writeAnswer } from './marks.mjs'

// The line(s) the card shows for an answer.
export function describe (r) {
  if (r.error) return `error: ${r.error}`
  const tail = [`thermos: ${r.thermos}, givens: ${r.givens}, ${r.seconds}s`, ...r.warnings]
  const based = r.marks || r.mark_lines
  if (based) tail.unshift(`using the light-blue marks: ${r.marks} cells, ${r.mark_lines} lines`)
  if (r.status === 'infeasible') {
    const clash = r.clash?.length ? r.clash.map((c) => `  ${c}`) : ['  (the rules alone)']
    return ['no network. These clash:', ...clash, ...tail].join('\n')
  }
  if (r.status !== 'found') return ['no network found before the time limit', ...tail].join('\n')
  const why = {
    exact: `${r.count} (every network found${based ? ', based on the light-blue marks' : ''})`,
    capped: `${r.count}+ (stopped at the cap of ${r.cap})`,
    timeout: `${r.count}+ (stopped at the time limit)`
  }[r.count_status]
  const lines = [`networks: ${why}`]
  if (r.count === 1 && r.count_status === 'exact') lines.push('unique!')
  lines.push(`forced numbers: ${Object.keys(r.forced_numbers).length}, forced edges: ${r.forced_edges.length}`)
  if (!r.forced_complete) lines.push('forced: cut short by the time limit, may be wrong (clear the marks to redo)')
  if (!r.possible_complete) lines.push('candidates: cut short by the time limit, may be too narrow (clear the marks to redo)')
  return [...lines, ...tail].join('\n')
}

// One "find all": post the board, write the answer, return what to say.
export async function findAll ({ getPu, genre, name, base, fetch }) {
  const pu = getPu()
  const size = `${pu.nx}x${pu.ny}`
  const max = genre.maxValue(pu)
  const board = { ...genre.read(pu, isMark), ...readMarks(pu, max) }
  let result
  try {
    const response = await fetch(new URL('solve', base), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ genre: name, action: 'find_all', board })
    })
    result = await response.json()
  } catch (error) {
    return `no answer from ${base} (is the solver running?): ${error.message}`
  }
  if (!result.error) {
    if (getPu() !== pu || `${pu.nx}x${pu.ny}` !== size) return 'the board changed during the solve: nothing written'
    writeAnswer(pu, genre.answer(result), max)
    pu.redraw()
  }
  return describe(result)
}

// The card itself, floating at the bottom right. Its colours are its own:
// the fork's dark theme would otherwise show pale text on the white box.
export function mountCard (document, send) {
  const card = document.createElement('div')
  card.id = 'penpa-bridge-card'
  card.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:99999;background:#fff;color:#111;' +
    'border:1px solid #888;padding:6px 8px;font:12px sans-serif;max-width:320px;box-shadow:0 1px 4px rgba(0,0,0,.3)'
  const button = document.createElement('button')
  button.type = 'button'
  button.textContent = 'Find all + candidates'
  const status = document.createElement('div')
  status.setAttribute('role', 'status')
  status.style.whiteSpace = 'pre-wrap'
  button.addEventListener('click', async () => {
    button.disabled = true
    status.textContent = 'solving...'
    try {
      status.textContent = await send()
    } catch (error) {
      status.textContent = `error: ${error.message}`
    } finally {
      button.disabled = false
      button.blur() // Penpa+ hotkeys go on working
    }
  })
  card.append(button, status)
  document.body.append(card)
  return card
}
