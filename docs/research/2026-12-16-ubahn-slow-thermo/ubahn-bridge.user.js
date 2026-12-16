// ==UserScript==
// @name         U-Bahn thermo bridge
// @namespace    grid-hunts
// @version      1
// @description  Send the Penpa+ board to the local U-Bahn slow-thermometer solver and draw its answer back
// @match        https://chinstrap45.github.io/penpa-edit/*
// @match        https://swaroopg92.github.io/penpa-edit/*
// @grant        GM_xmlhttpRequest
// @grant        unsafeWindow
// @connect      localhost
// ==/UserScript==

// Alt+Q or the button sends: pu.nx, pu.ny, pu.nx0, every thermometer (question
// and solution layers), the question layer's numbers and the edit link. The
// answer comes back from bridge_server.py: forced numbers are drawn in the
// solution layer in style 2, forced edges as solution lines in style 3. Each
// send first removes what the last answer drew, and nothing else.
(function () {
  'use strict'
  const URL = 'http://localhost:8765/board'
  let drawn = { number: [], line: [] }

  const panel = document.createElement('div')
  panel.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:99999;background:#fff;border:1px solid #888;' +
    'padding:6px 8px;font:12px sans-serif;max-width:320px;box-shadow:0 1px 4px rgba(0,0,0,.3)'
  const button = document.createElement('button')
  button.textContent = 'U-Bahn: solve (Alt+Q)'
  const clear = document.createElement('button')
  clear.textContent = 'clear'
  clear.style.marginLeft = '4px'
  const status = document.createElement('div')
  status.style.whiteSpace = 'pre-wrap'
  panel.append(button, clear, status)
  document.body.append(panel)

  function erase (pu) {
    for (const k of drawn.number) delete pu.pu_a.number[k]
    for (const k of drawn.line) delete pu.pu_a.line[k]
    drawn = { number: [], line: [] }
  }

  function draw (pu, result) {
    for (const [k, v] of Object.entries(result.forced_numbers || {})) {
      if (pu.pu_q.number[k]) continue
      pu.pu_a.number[k] = [String(v), 2, '1']
      drawn.number.push(k)
    }
    for (const [a, b] of result.forced_edges || []) {
      const k = `${a},${b}`
      if (pu.pu_a.line[k]) continue
      pu.pu_a.line[k] = 3
      drawn.line.push(k)
    }
  }

  function describe (r) {
    if (r.error) return 'error: ' + r.error
    if (r.status !== 'found') return `${r.status}: no network` + (r.count === null ? ' (time limit)' : '')
    const count = r.count_status === 'capped' ? `${r.count}+` : r.count_status === 'timeout' ? `${r.count}+ (time limit)` : r.count
    const lines = [
      `networks: ${count}`,
      `forced numbers: ${Object.keys(r.forced_numbers).length}, forced edges: ${r.forced_edges.length}`,
      `thermos: ${r.thermos}, givens: ${r.givens}, ${r.seconds}s`
    ]
    if (r.unknown_facts) lines.push(`facts not settled (time limit): ${r.unknown_facts}`)
    return lines.concat(r.warnings).join('\n')
  }

  function send () {
    const pu = unsafeWindow.pu
    erase(pu)
    const thermo = [...pu.pu_q.thermo, ...pu.pu_a.thermo].filter((t) => Array.isArray(t) && t.length > 0)
    const board = {
      nx: pu.nx,
      ny: pu.ny,
      nx0: pu.nx0,
      thermo: JSON.parse(JSON.stringify(thermo)),
      number: JSON.parse(JSON.stringify(pu.pu_q.number)),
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
        if (!r.error) draw(pu, r)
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

  button.addEventListener('click', send)
  clear.addEventListener('click', () => { const pu = unsafeWindow.pu; erase(pu); pu.redraw(); status.textContent = '' })
  document.addEventListener('keydown', (e) => {
    if (e.altKey && !e.ctrlKey && !e.shiftKey && e.key.toLowerCase() === 'q') { e.preventDefault(); send() }
  }, true)
})()
