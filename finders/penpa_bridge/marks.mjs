// The light-blue marks, the bridge's one protocol with the page whatever the
// genre: number style 8 and line style 9 in the Problem layer (`pu_q`), a
// colour only the bridge uses. A send holds them as truth; an answer
// overwrites the cells it settles and leaves the rest.

export const MARK_NUMBER = 8 // style.js set_font_style
export const MARK_LINE = 9 // style.js set_line_style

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
function batch (pu, fn) {
  const layer = pu.mode.qa
  pu.mode.qa = 'pu_q'
  const group = ++pu.undoredo_counter
  try {
    fn((arr, key, value) => {
      pu.record(arr, key, group)
      pu.pu_q[arr][key] = value
    })
  } finally {
    pu.mode.qa = layer
  }
}

// `answer` is {numbers: {index: values}, lines: [[index, index]]}. A cell
// holding anything but a mark is a given, and a line already there stays.
export function writeAnswer (pu, { numbers, lines }, maxValue) {
  batch(pu, (set) => {
    for (const [key, values] of Object.entries(numbers)) {
      const old = pu.pu_q.number[key]
      if (old && !isMark(old)) continue
      // Size '1' fills the cell; '5' is Penpa+'s small text, for candidates.
      const value = [markText(values, maxValue), MARK_NUMBER, values.length > 1 ? '5' : '1']
      if (!old || old[0] !== value[0] || old[2] !== value[2]) set('number', key, value)
    }
    for (const [a, b] of lines) {
      const key = `${a},${b}`
      if (!pu.pu_q.line[key]) set('line', key, MARK_LINE)
    }
  })
}
