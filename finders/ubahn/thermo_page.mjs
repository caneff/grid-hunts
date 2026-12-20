// The page module of the genre `ubahn-slow-thermo` (thermo_solve.py is its
// Python module): what a board reads from Penpa+'s `pu`, and which marks an
// answer draws. The bridge serves it to the page and owns the rest.

// What the card's genre dropdown and header call it, and the puzzle titles
// that pick it.
export const label = 'U-Bahn slow thermometers'
export const title = 'U-Bahn solver'
export const matchesTitle = (puzzleTitle) => /u-bahn/i.test(puzzleTitle)

// Number strips above and left of the grid: cross, branch, straight, turn.
const STRIPS = 4

// The board as thermo_solve.py reads it, less the bridge's own marks, which
// `isMark` picks out. A copy: the page may change while the solver runs.
export function read (pu, isMark) {
  return structuredClone({
    nx: pu.nx,
    ny: pu.ny,
    nx0: pu.nx0,
    thermo: [...pu.pu_q.thermo, ...pu.pu_a.thermo].filter((t) => Array.isArray(t) && t.length > 0),
    number: Object.fromEntries(Object.entries(pu.pu_q.number).filter(([, value]) => !isMark(value)))
  })
}

// A number counts cells of one kind in a row or column.
export const maxValue = (pu) => Math.max(pu.nx, pu.ny) - STRIPS

// What the board held, for the line under a verdict.
export const summary = (result) => `thermos: ${result.thermos}, givens: ${result.givens}`

// The edges of the answer's one network (a show-one answer, or a unique one):
// the card's grey preview, or its solve link's answer.
export const preview = (result) => result.edges ?? []

// {numbers: {index: values}, lines: [[index, index]]} of a find-all answer.
// A run cut short can hold several candidates for a cell it also calls
// forced: the candidates are what some network really showed, so they win.
export function answer (result) {
  const numbers = {}
  for (const [key, value] of Object.entries(result.forced_numbers ?? {})) numbers[key] = [value]
  for (const [key, values] of Object.entries(result.possible ?? {})) {
    if (values.length > 1 || !(key in numbers)) numbers[key] = values
  }
  return { numbers, lines: result.forced_edges ?? [] }
}
