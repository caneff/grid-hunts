// The U-Bahn thermo bridge itself (2026-12-16). Not installed: the loader
// `ubahn-bridge.user.js` fetches this file from bridge_server.py on every page
// load and runs it with `unsafeWindow` and `GM_xmlhttpRequest` passed in, so
// a change here reaches the page on its next reload.
//
// Alt+Q or the solve button sends: pu.nx, pu.ny, pu.nx0, every thermometer
// (question and solution layers), the question layer's numbers and the edit
// link. The answer comes back from bridge_server.py and is written into the
// Problem layer in light blue, a colour only the bridge uses (number style 8,
// line style 9): forced numbers, forced edges as lines. They are ordinary
// marks there: delete works on them, and one Ctrl+Z takes back a whole
// answer (its writes share one undo group). Recolour one to make it a given.
// As SudokuMaker holds pencil marks (README), every send holds the marks as
// truth: a marked number cell takes one of its marked values ("2", "0-4",
// "0246"), a marked line is on. So each answer only narrows them; clear
// them all to work from the puzzle alone again.
// Alt+R or the ranges button does the same and also writes, small, every
// value each other number can still take ("2-4", or "024" when there is a
// gap). The panel says why the count stopped, and on a board with no network
// which thermometers, givens and marks clash. An answer overwrites the marks
// of the cells it settles and leaves the rest. A run cut short by the time
// limit still writes what it found, as SudokuMaker does: forced numbers then
// may be wrong and ranges too narrow, and they are held as truth until
// cleared; the panel says so. The clear button removes every
// light-blue mark: clear before sharing the puzzle.
(function () {
  'use strict'
  const URL = 'http://localhost:8765/board'
  const MARK_NUMBER = 8 // light blue (style.js set_font_style)
  const MARK_LINE = 9 // light blue (style.js set_line_style)

  const panel = document.createElement('div')
  panel.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:99999;background:#fff;color:#111;border:1px solid #888;' +
    'padding:6px 8px;font:12px sans-serif;max-width:320px;box-shadow:0 1px 4px rgba(0,0,0,.3)'
  const button = document.createElement('button')
  button.textContent = 'U-Bahn: solve (Alt+Q)'
  const rangesButton = document.createElement('button')
  rangesButton.textContent = 'ranges (Alt+R)'
  rangesButton.style.marginLeft = '4px'
  const clear = document.createElement('button')
  clear.textContent = 'clear'
  clear.style.marginLeft = '4px'
  const status = document.createElement('div')
  status.style.whiteSpace = 'pre-wrap'
  // The two limits SudokuMaker offers: how many networks to count, and how
  // long each clingo run (count, forced, ranges) may take. Kept per browser.
  const SETTINGS = 'ubahn-bridge-limits'
  const limits = Object.assign({ cap: 50, seconds: 20 }, JSON.parse(localStorage.getItem(SETTINGS) || '{}'))
  const limitRow = document.createElement('div')
  limitRow.style.marginTop = '4px'
  function limitInput (label, key) {
    const wrap = document.createElement('label')
    wrap.style.marginRight = '8px'
    const input = document.createElement('input')
    input.type = 'number'
    input.min = '1'
    input.value = limits[key]
    input.style.width = '4em'
    input.addEventListener('change', () => {
      const v = Number(input.value)
      if (v > 0) { limits[key] = v; localStorage.setItem(SETTINGS, JSON.stringify(limits)) } else input.value = limits[key]
    })
    input.addEventListener('keydown', (e) => e.stopPropagation()) // keep Penpa+ hotkeys out of the field
    wrap.append(label + ' ', input)
    return wrap
  }
  limitRow.append(limitInput('networks up to', 'cap'), limitInput('seconds per run', 'seconds'))
  panel.append(button, rangesButton, clear, limitRow, status)
  document.body.append(panel)

  const isMark = (v) => Array.isArray(v) && v[1] === MARK_NUMBER

  // Every write goes through Penpa+'s own record(), in the Problem layer, under
  // one group counter, so undo treats the whole batch as one step.
  function batch (pu, fn) {
    const qa = pu.mode.qa
    pu.mode.qa = 'pu_q'
    pu.undoredo_counter++
    const group = pu.undoredo_counter
    const set = (arr, k, value) => {
      pu.record(arr, k, group)
      if (value === undefined) delete pu.pu_q[arr][k]
      else pu.pu_q[arr][k] = value
    }
    try { fn(set) } finally { pu.mode.qa = qa }
  }

  function erase (pu, set) {
    for (const [k, v] of Object.entries(pu.pu_q.number)) if (isMark(v)) set('number', k)
    for (const [k, v] of Object.entries(pu.pu_q.line)) if (v === MARK_LINE) set('line', k)
  }

  function shown (values) {
    const contiguous = values.every((v, i) => i === 0 || v === values[i - 1] + 1)
    return contiguous && values.length > 2 ? `${values[0]}-${values[values.length - 1]}` : values.join('')
  }

  // The values a light-blue number mark allows: "2", "0-4" or "0246".
  function markValues (text) {
    const range = /^(\d+)-(\d+)$/.exec(text)
    if (range) {
      const out = []
      for (let v = Number(range[1]); v <= Number(range[2]); v++) out.push(v)
      return out
    }
    return /^\d+$/.test(text) ? [...text].map(Number) : []
  }

  // Marks only narrow, so an answer overwrites a cell's mark and never erases
  // one: a cell it does not settle keeps the mark it had, still true.
  function draw (pu, result, withRanges) {
    batch(pu, (set) => {
      const put = (k, value) => {
        const old = pu.pu_q.number[k]
        if (old && !isMark(old)) return // a given
        if (!old || old[0] !== value[0] || old[2] !== value[2]) set('number', k, value)
      }
      for (const [k, v] of Object.entries(result.forced_numbers || {})) put(k, [String(v), MARK_NUMBER, '1'])
      for (const [a, b] of result.forced_edges || []) {
        const k = `${a},${b}`
        if (!pu.pu_q.line[k]) set('line', k, MARK_LINE)
      }
      if (withRanges) {
        for (const [k, values] of Object.entries(result.possible || {})) {
          if (values.length > 1) put(k, [shown(values), MARK_NUMBER, '5'])
        }
      }
    })
  }

  function describe (r) {
    if (r.error) return 'error: ' + r.error
    const based = r.marks || r.mark_lines ? ' (based on the light-blue marks)' : ''
    const tail = [`thermos: ${r.thermos}, givens: ${r.givens}, ${r.seconds}s`].concat(r.warnings)
    if (based) tail.unshift(`using the light-blue marks: ${r.marks} cells, ${r.mark_lines} lines`)
    if (r.status === 'infeasible') {
      const clash = (r.clash || []).map((c) => '  ' + c)
      return ['no network. These clash:'].concat(clash.length ? clash : ['  (the rules alone)'], tail).join('\n')
    }
    if (r.status !== 'found') return ['no network found before the time limit'].concat(tail).join('\n')
    const why = {
      exact: `${r.count} (every network found${based})`,
      capped: `${r.count}+ (stopped at the cap of ${r.cap})`,
      timeout: `${r.count}+ (stopped at the time limit)`
    }[r.count_status]
    const lines = [`networks: ${why}`]
    if (r.count === 1 && r.count_status === 'exact') lines.push('unique!')
    lines.push(`forced numbers: ${Object.keys(r.forced_numbers).length}, forced edges: ${r.forced_edges.length}`)
    if (!r.forced_complete) lines.push('forced: cut short by the time limit, may be wrong (clear to redo)')
    if (!r.possible_complete) lines.push('ranges: cut short by the time limit, may be too narrow (clear to redo)')
    return lines.concat(tail).join('\n')
  }

  function send (withRanges) {
    const pu = unsafeWindow.pu
    const thermo = [...pu.pu_q.thermo, ...pu.pu_a.thermo].filter((t) => Array.isArray(t) && t.length > 0)
    const board = {
      nx: pu.nx,
      ny: pu.ny,
      nx0: pu.nx0,
      thermo: JSON.parse(JSON.stringify(thermo)),
      number: Object.fromEntries(Object.entries(JSON.parse(JSON.stringify(pu.pu_q.number))).filter(([, v]) => !isMark(v))),
      marks: Object.fromEntries(Object.entries(pu.pu_q.number).filter(([, v]) => isMark(v)).map(([k, v]) => [k, markValues(String(v[0]))])),
      mark_lines: Object.entries(pu.pu_q.line).filter(([, v]) => v === MARK_LINE).map(([k]) => k.split(',').map(Number)),
      cap: Math.round(limits.cap),
      seconds: limits.seconds,
      link: pu.maketext()
    }
    status.textContent = 'solving...'
    GM_xmlhttpRequest({
      method: 'POST',
      url: URL,
      data: JSON.stringify(board),
      headers: { 'Content-Type': 'application/json' },
      timeout: 600000,
      onload: (res) => {
        let r
        try { r = JSON.parse(res.responseText) } catch (e) { r = { error: res.status + ' ' + res.responseText.slice(0, 200) } }
        if (!r.error) draw(pu, r, withRanges)
        pu.redraw()
        status.textContent = describe(r)
      },
      onerror: () => { status.textContent = 'no answer from ' + URL + ' (is bridge_server.py running?)' },
      ontimeout: () => { status.textContent = 'timed out' }
    })
  }

  // Thermometer editing as on SudokuMaker: a press on the tip of a thermometer
  // picks that thermometer up again instead of starting a new one, so dragging
  // back shortens it (Penpa+'s own re_special pops the last cell) and dragging
  // on lengthens it. Penpa+'s drag works on the last thermometer in the list,
  // so the picked one swaps places with it; both places are recorded first, so
  // one undo puts them back. Patched on the live `pu`, again whenever a new
  // grid or a loaded link replaces it.
  function reopenTip (num, arr) {
    if (arr !== 'thermo' && arr !== 'nobulbthermo') return false
    const list = this[this.mode.qa][arr]
    for (let i = list.length - 1; i >= 0; i--) {
      const t = list[i]
      if (!t || t.length < 2 || t[t.length - 1] !== num) continue
      const j = list.length - 1
      this.record(arr, i)
      if (i !== j) {
        this.record(arr, j)
        ;[list[i], list[j]] = [list[j], list[i]]
        const col = this[this.mode.qa + '_col'][arr]
        if (col) [col[i], col[j]] = [col[j], col[i]]
      }
      this.drawing = true
      this.last = num
      return true
    }
    return false
  }
  setInterval(() => {
    const pu = unsafeWindow.pu
    if (!pu || pu.__tipPatched) return
    const down = pu.re_specialdown
    pu.re_specialdown = function (num, arr) {
      if (!reopenTip.call(this, num, arr)) down.call(this, num, arr)
    }
    pu.__tipPatched = true
  }, 500)

  button.addEventListener('click', () => send(false))
  rangesButton.addEventListener('click', () => send(true))
  clear.addEventListener('click', () => {
    const pu = unsafeWindow.pu
    batch(pu, (set) => erase(pu, set))
    pu.redraw()
    status.textContent = ''
  })
  document.addEventListener('keydown', (e) => {
    if (!e.altKey || e.ctrlKey || e.shiftKey) return
    const key = e.key.toLowerCase()
    if (key === 'q' || key === 'r') { e.preventDefault(); send(key === 'r') }
  }, true)
})()
