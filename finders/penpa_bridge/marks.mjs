// The light-blue marks, the bridge's one protocol with the page whatever the
// genre: number style 8 and line style 9 in the Problem layer (`pu_q`), a
// colour only the bridge uses. A send holds them as truth; an answer
// overwrites the cells it settles and leaves the rest. Because the marks can
// be the solution, the guard on Penpa+'s links and the solve link are here too.

const MARK_NUMBER = 8 // style.js set_font_style
const MARK_LINE = 9 // style.js set_line_style

// Show one network's grey (style.js set_line_style), which a setter can also
// draw with: the preview is told apart by the keys it drew, kept on `pu`.
const PREVIEW_LINE = 5

export const isMark = (value) => Array.isArray(value) && value[1] === MARK_NUMBER

// From this value up a run of digits no longer reads one value a digit, so
// such a board's marks use commas.
const commas = (maxValue) => maxValue >= 10

// A mark's text for its values, ascending: "0246", a run of three or more as
// "0-4", and "0,2,10" on a board where a value can reach 10.
export function markText (values, maxValue) {
  const run = values.every((v, i) => i === 0 || v === values[i - 1] + 1)
  if (run && values.length > 2) return `${values[0]}-${values.at(-1)}`
  return values.join(commas(maxValue) ? ',' : '')
}

// The values a mark allows; none for text that is no mark.
export function markValues (text, maxValue) {
  const range = /^(\d+)-(\d+)$/.exec(text)
  if (range) {
    const [first, last] = [Number(range[1]), Number(range[2])]
    return Array.from({ length: Math.max(0, last - first + 1) }, (_, i) => first + i)
  }
  if (!/^\d+(,\d+)*$/.test(text)) return []
  if (text.includes(',') || commas(maxValue)) return text.split(',').map(Number)
  return [...text].map(Number)
}

// The marks as a board carries them: cell index -> values, and the marked
// lines as pairs of cell indices.
export function readMarks (pu, maxValue) {
  return {
    marks: Object.fromEntries(Object.entries(pu.pu_q.number)
      .filter(([, value]) => isMark(value))
      .map(([key, value]) => [key, markValues(String(value[0]), maxValue)])),
    mark_lines: Object.entries(pu.pu_q.line)
      .filter(([, style]) => style === MARK_LINE)
      .map(([key]) => key.split(',').map(Number))
  }
}

// Every write of `fn` goes through Penpa+'s own record(), in the Problem
// layer, under one group number, so one undo takes back all of them.
// A `value` of undefined removes the entry. Returns the group, for a later
// batch to join.
function batch (pu, fn, group = ++pu.undoredo_counter) {
  const layer = pu.mode.qa
  pu.mode.qa = 'pu_q'
  try {
    fn((arr, key, value) => {
      pu.record(arr, key, group)
      if (value === undefined) delete pu.pu_q[arr][key]
      else pu.pu_q[arr][key] = value
    })
  } finally {
    pu.mode.qa = layer
  }
  return group
}

// Remove every light-blue mark, number and line, as one undo step. Returns how
// many of each went, and the undo group.
export function clearMarks (pu) {
  const cells = Object.keys(pu.pu_q.number).filter((key) => isMark(pu.pu_q.number[key]))
  const lines = Object.keys(pu.pu_q.line).filter((key) => pu.pu_q.line[key] === MARK_LINE)
  const group = batch(pu, (set) => {
    for (const key of cells) set('number', key)
    for (const key of lines) set('line', key)
  })
  return { cells: cells.length, lines: lines.length, group }
}

// The preview is not an answer: it stays out of the undo history, and only
// edges with no line yet are drawn.
export function drawPreview (pu, lines) {
  guardLinks(pu)
  pu.bridgePreview = lines.map(([a, b]) => `${a},${b}`).filter((key) => !pu.pu_q.line[key])
  for (const key of pu.bridgePreview) pu.pu_q.line[key] = PREVIEW_LINE
}

// The writers of the links a solver gets. Penpa+'s answer-check and replay
// links go through maketext_solve.
const SOLVE_LINKS = ['maketext_solve', 'maketext_compsolve']

const without = (entries, drop) => Object.fromEntries(Object.entries(entries).filter(([key, value]) => !drop(key, value)))

// Every saved or shared form of a puzzle is written by one of Penpa+'s
// `maketext*` methods. While one runs it sees a Problem layer without the
// preview, and a solve link's writer sees one without the marks too: on a
// unique board either is the solution. The edit link and the duplicate keep
// the marks, which a send holds as truth.
export function guardLinks (pu) {
  if (!pu || pu.linksGuarded) return
  const names = new Set()
  for (let at = pu; at && at !== Object.prototype; at = Object.getPrototypeOf(at)) {
    for (const name of Object.getOwnPropertyNames(at)) {
      if (name.startsWith('maketext') && typeof pu[name] === 'function') names.add(name)
    }
  }
  for (const name of names) {
    const write = pu[name]
    const solving = SOLVE_LINKS.includes(name)
    pu[name] = function (...args) {
      const { number, line } = this.pu_q
      const preview = new Set(this.bridgePreview ?? [])
      this.pu_q.line = without(line, (key, style) =>
        (style === PREVIEW_LINE && preview.has(key)) || (solving && style === MARK_LINE))
      if (solving) this.pu_q.number = without(number, (key, value) => isMark(value))
      try {
        return write.apply(this, args)
      } finally {
        Object.assign(this.pu_q, { number, line })
      }
    }
  }
  pu.linksGuarded = true
}

// How the page holds its answer check, as one way to read and write it: a Set
// of box ids in `pu.answer_check` (chinstrap45/penpa-edit#916), else the
// checkboxes of its answer check table. `lineOnly()` leaves only the line
// check on and returns what puts the page's own back.
function answerCheck (pu, boxes) {
  const { answer_check: ids } = pu
  if (ids instanceof Set) {
    const held = [...ids]
    return {
      lineOnly () {
        ids.clear()
        ids.add('sol_loopline')
        return () => { ids.clear(); held.forEach((id) => ids.add(id)) }
      }
    }
  }
  const ticked = boxes.map((box) => box.checked)
  return {
    lineOnly () {
      for (const box of boxes) box.checked = box.id === 'sol_loopline'
      return () => boxes.forEach((box, i) => { box.checked = ticked[i] })
    }
  }
}

// Penpa+'s answer-check link for the board as a puzzle to solve: no marks, the
// network `edges` as the answer in the Solution layer, and the answer check on
// for lines only. `boxes` are the checkboxes of Penpa+'s answer check table,
// read where the page has no `pu.answer_check` Set. The page's board and its
// check are put back.
export function solveLink (pu, edges, boxes) {
  guardLinks(pu)
  const { line } = pu.pu_a
  const { thermo } = pu.pu_q
  const multi = pu.multisolution
  // Green, the style Penpa+'s "Line" answer check compares.
  pu.pu_a.line = Object.fromEntries(edges.map(([a, b]) => [`${a},${b}`, 3]))
  // A solve link carries the Problem layer only.
  pu.pu_q.thermo = [...thermo, ...pu.pu_a.thermo]
  const putBack = answerCheck(pu, boxes).lineOnly()
  // A lines-only check is not a several-answers one.
  pu.multisolution = false
  try {
    return pu.maketext_solve_solution()
  } finally {
    pu.pu_a.line = line
    pu.pu_q.thermo = thermo
    putBack()
    pu.multisolution = multi
  }
}

// A line the setter has since changed is theirs, and stays.
export function clearPreview (pu) {
  for (const key of pu.bridgePreview ?? []) {
    if (pu.pu_q.line[key] === PREVIEW_LINE) delete pu.pu_q.line[key]
  }
  pu.bridgePreview = []
}

// `answer` is {numbers: {index: values}, lines: [[index, index]]}. A cell
// holding anything but a mark is a given, and a line already there stays.
// `group` joins the answer to an earlier batch's undo step. The cells in `keep`
// are left as they are.
export function writeAnswer (pu, { numbers, lines }, maxValue, group, keep = []) {
  batch(pu, (set) => {
    for (const [key, values] of Object.entries(numbers)) {
      const old = pu.pu_q.number[key]
      if ((old && !isMark(old)) || keep.includes(key)) continue
      // Size '1' fills the cell; '5' is Penpa+'s small text, for candidates.
      const value = [markText(values, maxValue), MARK_NUMBER, values.length > 1 ? '5' : '1']
      if (!old || old[0] !== value[0] || old[2] !== value[2]) set('number', key, value)
    }
    for (const [a, b] of lines) {
      const key = `${a},${b}`
      if (!pu.pu_q.line[key]) set('line', key, MARK_LINE)
    }
  }, group)
}
