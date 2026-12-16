// PROTOTYPE, throwaway (2026-12-16): what should the U-Bahn bridge card look
// like on the fork's edit page? Three structurally different variants on the
// live page, switched from the bar at the bottom centre. Nothing here solves:
// buttons only change the shown state and the log is fake. The grey preview
// toggle draws a fake network on the board and takes it away again.
//
//   A  Side dock    — a full-height column docked on the right
//   B  Board toolbar — one slim floating bar, log and settings pop up from it
//   C  Desk card    — a card in the fork's own card style, with tabs
//
// States, from the bar: idle, running (Stop shown), server down.
(function () {
  'use strict'
  const KEY = 'ubahn-proto-card'
  const saved = JSON.parse(localStorage.getItem(KEY) || '{}')
  const st = Object.assign({ variant: 'A', state: 'idle', collapsed: false, docked: true, tab: 'solve', open: '' }, saved)
  const save = () => localStorage.setItem(KEY, JSON.stringify(st))

  const C = {
    page: '#16181d', card: '#1f2229', card2: '#262a33', edge: '#343944', ink: '#e3e6eb', muted: '#9aa1ad',
    head: '#c3c8d2', accent: '#3b7ddd', accentInk: '#fff', mark: '#4aa3ff', preview: '#9aa0a6', warn: '#e0a14a', bad: '#e06a5a', good: '#5cc27a'
  }
  const css = document.createElement('style')
  css.textContent = `
  .ubp, .ubp * { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
  .ubp { color: ${C.ink}; font-size: 13px; z-index: 99990; }
  .ubp button { white-space: nowrap; font: inherit; color: ${C.ink}; background: ${C.card2}; border: 1px solid ${C.edge}; border-radius: 5px; padding: 5px 10px; cursor: pointer; }
  .ubp button:hover { border-color: #56606f; }
  .ubp button.primary { background: ${C.accent}; border-color: ${C.accent}; color: ${C.accentInk}; }
  .ubp button.stop { background: ${C.bad}; border-color: ${C.bad}; color: #fff; }
  .ubp button:disabled { opacity: .4; cursor: default; }
  .ubp select, .ubp input[type=number] { font: inherit; color: ${C.ink}; background: ${C.page}; border: 1px solid ${C.edge}; border-radius: 4px; padding: 3px 6px; }
  .ubp input[type=number] { width: 5em; }
  .ubp .muted { color: ${C.muted}; }
  .ubp .head { color: ${C.head}; font-size: 11px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; }
  .ubp .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; vertical-align: middle; }
  .ubp .entry { border-left: 3px solid ${C.edge}; padding: 4px 8px; margin: 6px 0; background: ${C.card2}; border-radius: 0 4px 4px 0; }
  .ubp .entry .verdict { white-space: pre-wrap; font-size: 12px; margin-top: 2px; }
  .ubp .spin { display: inline-block; width: 10px; height: 10px; border: 2px solid ${C.muted}; border-top-color: transparent; border-radius: 50%; animation: ubpspin .8s linear infinite; vertical-align: middle; margin-right: 6px; }
  @keyframes ubpspin { to { transform: rotate(360deg) } }
  .ubp label.row { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin: 6px 0; }
  .ubp-bar { position: fixed; left: 50%; bottom: 10px; transform: translateX(-50%); z-index: 99999; background: #fff; color: #111; border-radius: 999px;
    padding: 5px 12px; box-shadow: 0 2px 10px rgba(0,0,0,.5); font: 12px system-ui; display: flex; gap: 8px; align-items: center; }
  .ubp-bar button { font: inherit; border: 1px solid #bbb; background: #f4f4f4; border-radius: 999px; padding: 2px 9px; cursor: pointer; color: #111; }
  .ubp-bar button.on { background: #111; color: #fff; border-color: #111; }
  `
  document.head.append(css)

  const LOG = [
    { action: 'Find all + candidates', at: '13:22', secs: 0.3, marks: '64 cells, 3 lines', kind: 'good',
      lines: ['networks: 50+ (stopped at the cap of 50)', 'forced numbers: 26, forced edges: 3', 'based on the light-blue marks'] },
    { action: 'Check', at: '13:20', secs: 0.1, marks: '64 cells, 3 lines', kind: 'warn', lines: ['not unique (2+ networks)'] },
    { action: 'Find all + candidates', at: '13:15', secs: 20.3, marks: 'none', kind: 'warn',
      lines: ['networks: 50+ (stopped at the cap of 50)', 'ranges: cut short by the time limit, may be too narrow (clear to redo)'] },
    { action: 'Show one network', at: '13:12', secs: 0.04, marks: 'none', kind: 'good', lines: ['one network shown in grey (not held)'] },
    { action: 'Check', at: '13:10', secs: 0.05, marks: 'none', kind: 'bad',
      lines: ['no network. These clash:', '  thermometer 1 (r1 turn to r2 turn)', '  given r1 turn = 2', '  given r2 turn = 0'] }
  ]
  const colourOf = (k) => ({ good: C.good, warn: C.warn, bad: C.bad }[k])
  const h = (tag, props = {}, ...kids) => {
    const e = document.createElement(tag)
    for (const [k, v] of Object.entries(props)) {
      if (v == null) continue
      if (k === 'style') e.style.cssText = v
      else if (k.startsWith('on')) e.addEventListener(k.slice(2), v)
      else e.setAttribute(k, v)
    }
    for (const kid of kids.flat(Infinity)) if (kid != null && kid !== false) e.append(kid)
    return e
  }
  const setState = (s) => { st.state = s; save(); render() }
  const entry = (e) => h('div', { class: 'entry', style: `border-left-color:${colourOf(e.kind)}` },
    h('div', {}, h('b', {}, e.action), h('span', { class: 'muted' }, `  ${e.at} · ${e.secs}s · marks: ${e.marks}`)),
    h('div', { class: 'verdict' }, e.lines.join('\n')))
  const genreSelect = () => h('select', {}, h('option', {}, 'U-Bahn: slow thermometers'), h('option', {}, '(none)'))
  const serverDot = () => {
    const [c, t] = { idle: [C.good, 'solver ready'], running: [C.mark, 'solving…'], down: [C.bad, 'solver not running'] }[st.state]
    return h('span', { class: 'muted' }, h('span', { class: 'dot', style: `background:${c}` }), t)
  }
  const actions = (layout) => {
    const off = st.state !== 'idle'
    const b = (label, cls, sub) => h('button', { class: cls || '', disabled: off ? '' : null, onclick: () => setState('running'), title: sub || '' },
      label, layout === 'tall' && sub ? h('div', { class: 'muted', style: 'font-size:11px;margin-top:2px' }, sub) : null)
    const list = [
      b('Find all + candidates', 'primary', 'every network up to the cap; writes forced numbers, ranges and edges'),
      b('Check', '', 'counts to 2, writes nothing'),
      b('Show one network', '', 'grey preview, never held as truth'),
      b('Clear marks', '', 'removes every light-blue mark')
    ]
    for (const x of list) if (off) x.disabled = true
    return list
  }
  const stopRow = () => h('div', { style: 'display:flex;align-items:center;gap:8px' },
    h('span', {}, h('span', { class: 'spin' }), 'Find all + candidates · 3.2s'),
    h('button', { class: 'stop', onclick: () => setState('idle') }, 'Stop'))
  const startServer = (big) => h('div', { style: `display:flex;${big ? 'flex-direction:column;align-items:flex-start;gap:8px;padding:10px 0' : 'align-items:center;gap:8px'}` },
    h('span', {}, h('span', { class: 'dot', style: `background:${C.bad}` }), 'The solver is not running.'),
    h('button', { class: 'primary', onclick: () => setState('idle') }, 'Start server'))
  const settings = () => h('div', {},
    h('label', { class: 'row' }, 'Networks up to', h('input', { type: 'number', value: '50' })),
    h('label', { class: 'row' }, 'Seconds per run', h('input', { type: 'number', value: '20' })),
    h('label', { class: 'row' }, 'Clear marks first', h('input', { type: 'checkbox' })),
    h('label', { class: 'row' }, 'Thermometer tip-drag', h('input', { type: 'checkbox', checked: '' })))
  function draggable (el, handle) {
    handle.style.cursor = 'move'
    handle.addEventListener('mousedown', (e) => {
      if (e.target.closest('button,select,input')) return
      const r = el.getBoundingClientRect(); const dx = e.clientX - r.left; const dy = e.clientY - r.top
      const move = (m) => { el.style.left = (m.clientX - dx) + 'px'; el.style.top = (m.clientY - dy) + 'px'; el.style.right = 'auto'; el.style.bottom = 'auto'; el.style.transform = 'none' }
      const up = () => { removeEventListener('mousemove', move); removeEventListener('mouseup', up) }
      addEventListener('mousemove', move); addEventListener('mouseup', up); e.preventDefault()
    })
  }

  // A: a full-height column docked on the right, sections stacked, log fills the rest.
  function variantA () {
    if (st.collapsed) {
      return h('div', { class: 'ubp', style: `position:fixed;right:0;top:120px;background:${C.card};border:1px solid ${C.edge};border-right:0;border-radius:6px 0 0 6px;padding:10px 6px;writing-mode:vertical-rl;cursor:pointer`,
        onclick: () => { st.collapsed = false; save(); render() } }, h('span', { class: 'head' }, 'U-Bahn solver ◂'))
    }
    return h('div', { class: 'ubp', style: `position:fixed;top:0;right:0;bottom:0;width:340px;background:${C.card};border-left:1px solid ${C.edge};display:flex;flex-direction:column;box-shadow:-4px 0 16px rgba(0,0,0,.35)` },
      h('div', { style: `padding:10px 12px;border-bottom:1px solid ${C.edge};display:flex;align-items:center;justify-content:space-between` },
        h('span', { class: 'head' }, 'U-Bahn solver'),
        h('button', { onclick: () => { st.collapsed = true; save(); render() }, title: 'collapse' }, '▸')),
      h('div', { style: `padding:10px 12px;border-bottom:1px solid ${C.edge};display:grid;gap:8px` }, genreSelect(), serverDot()),
      h('div', { style: `padding:10px 12px;border-bottom:1px solid ${C.edge};display:grid;gap:6px` },
        st.state === 'down' ? startServer(true) : st.state === 'running' ? stopRow() : actions('tall')),
      h('details', { style: `padding:8px 12px;border-bottom:1px solid ${C.edge}` }, h('summary', { class: 'head', style: 'cursor:pointer' }, 'Settings'), settings()),
      h('div', { style: 'padding:8px 12px;overflow:auto;flex:1' }, h('div', { class: 'head' }, 'Log'), LOG.map(entry)))
  }

  // B: one slim floating bar; the last verdict inline, log and settings pop up.
  function variantB () {
    const bar = h('div', { class: 'ubp', style: `position:fixed;left:50%;bottom:56px;transform:translateX(-50%);background:${C.card};border:1px solid ${C.edge};border-radius:10px;padding:6px 8px;box-shadow:0 4px 16px rgba(0,0,0,.45)` })
    const grip = h('span', { class: 'muted', style: 'padding:0 4px;font-size:16px', title: 'drag' }, '⠿')
    let row
    if (st.state === 'down') row = h('div', { style: 'display:flex;align-items:center;gap:8px' }, grip, startServer(false))
    else {
      const last = LOG[0]
      row = h('div', { style: 'display:flex;align-items:center;gap:6px' }, grip,
        h('span', { class: 'head', style: 'margin-right:4px;white-space:nowrap' }, 'U-Bahn'),
        st.state === 'running' ? stopRow() : actions('wide'),
        h('span', { style: `width:1px;height:22px;background:${C.edge};margin:0 4px` }),
        st.state === 'idle' ? h('span', { style: 'max-width:260px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis', title: last.lines.join('\n') },
          h('span', { class: 'dot', style: `background:${colourOf(last.kind)}` }), last.lines[0]) : null,
        h('button', { onclick: () => { st.open = st.open === 'log' ? '' : 'log'; save(); render() } }, 'Log'),
        h('button', { onclick: () => { st.open = st.open === 'set' ? '' : 'set'; save(); render() }, title: 'settings' }, '⚙'))
    }
    bar.append(row)
    if (st.open) {
      bar.prepend(h('div', { style: `position:absolute;bottom:calc(100% + 6px);right:0;width:360px;max-height:420px;overflow:auto;background:${C.card};border:1px solid ${C.edge};border-radius:8px;padding:8px 10px;box-shadow:0 4px 16px rgba(0,0,0,.45)` },
        st.open === 'log' ? [h('div', { class: 'head' }, 'Log'), LOG.map(entry)]
          : [h('div', { class: 'head' }, 'Settings'), h('label', { class: 'row' }, 'Genre', genreSelect()), settings()]))
    }
    draggable(bar, grip)
    return bar
  }

  // C: a card in the fork's own style (▼ TITLE header, ×), with tabs.
  function variantC () {
    const card = h('div', { class: 'ubp', style: `position:fixed;right:24px;top:160px;width:330px;background:${C.card};border:1px solid ${C.edge};border-radius:6px;box-shadow:0 2px 10px rgba(0,0,0,.4)` })
    const head = h('div', { style: `display:flex;align-items:center;gap:8px;padding:8px 10px;border-bottom:${st.collapsed ? '0' : '1px solid ' + C.edge}` },
      h('span', { style: 'cursor:pointer', onclick: () => { st.collapsed = !st.collapsed; save(); render() } }, st.collapsed ? '▶' : '▼'),
      h('span', { class: 'head', style: 'flex:1' }, 'U-Bahn solver'),
      st.state === 'running' ? h('span', { class: 'spin' }) : null,
      h('button', { style: 'padding:1px 6px', title: 'dock right' }, '⇥'))
    card.append(head)
    draggable(card, head)
    if (st.collapsed) return card
    const tabs = h('div', { style: `display:flex;border-bottom:1px solid ${C.edge}` }, ['solve', 'log', 'settings'].map((t) =>
      h('div', { style: `flex:1;text-align:center;padding:6px;cursor:pointer;${st.tab === t ? `border-bottom:2px solid ${C.accent};color:${C.ink}` : `color:${C.muted}`}`,
        onclick: () => { st.tab = t; save(); render() } }, t[0].toUpperCase() + t.slice(1))))
    card.append(tabs)
    const body = h('div', { style: 'padding:10px' })
    if (st.tab === 'solve') {
      if (st.state === 'down') body.append(startServer(true))
      else {
        const last = LOG[0]
        body.append(h('div', { style: 'display:flex;justify-content:space-between;align-items:center;margin-bottom:8px' }, genreSelect()),
          h('div', { style: `background:${C.page};border:1px solid ${C.edge};border-radius:6px;padding:10px;margin-bottom:10px` },
            h('div', { style: 'font-size:22px;font-weight:700' }, '50+ networks'),
            h('div', { class: 'muted' }, 'forced numbers 26 · forced edges 3'),
            h('div', { class: 'muted', style: 'font-size:11px;margin-top:4px' }, `${last.action} · ${last.secs}s · based on the light-blue marks (${last.marks})`)),
          st.state === 'running' ? stopRow() : (() => {
            const [primary, ...rest] = actions('wide')
            primary.style.width = '100%'; primary.style.padding = '8px'
            return h('div', { style: 'display:grid;gap:6px' }, primary, h('div', { style: 'display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px' }, rest))
          })())
      }
    } else if (st.tab === 'log') body.append(h('div', { style: 'max-height:380px;overflow:auto' }, LOG.map(entry)))
    else body.append(settings())
    card.append(body)
    return card
  }

  // The grey preview: a fake network round the grid's outer ring, never held.
  let previewKeys = []
  function preview (on) {
    const pu = unsafeWindow.pu
    for (const k of previewKeys) delete pu.pu_q.line[k]
    previewKeys = []
    if (on) {
      const g = 6; const n = pu.nx - 4; const idx = (r, c) => g + c + (g + r) * pu.nx0
      const ring = []
      for (let c = 0; c < n; c++) ring.push([0, c])
      for (let r = 1; r < n; r++) ring.push([r, n - 1])
      for (let c = n - 2; c >= 0; c--) ring.push([n - 1, c])
      for (let r = n - 2; r >= 1; r--) ring.push([r, 0])
      ring.push(ring[0])
      for (let i = 0; i + 1 < ring.length; i++) {
        const [a, b] = [idx(...ring[i]), idx(...ring[i + 1])].sort((x, y) => x - y)
        const k = `${a},${b}`
        if (!pu.pu_q.line[k]) { pu.pu_q.line[k] = 5; previewKeys.push(k) }
      }
    }
    pu.redraw()
  }

  let root = null
  const names = { A: 'Side dock', B: 'Board toolbar', C: 'Desk card' }
  function render () {
    root?.remove()
    root = { A: variantA, B: variantB, C: variantC }[st.variant]()
    document.body.append(root)
    renderBar()
  }
  let bar = null
  function renderBar () {
    bar?.remove()
    const keys = Object.keys(names); const i = keys.indexOf(st.variant)
    const go = (d) => { st.variant = keys[(i + d + keys.length) % keys.length]; st.open = ''; save(); render() }
    const stateBtn = (s, label) => h('button', { class: st.state === s ? 'on' : '', onclick: () => setState(s) }, label)
    bar = h('div', { class: 'ubp-bar' },
      h('b', {}, 'PROTOTYPE'),
      h('button', { onclick: () => go(-1) }, '◀'), h('span', {}, `${st.variant} (${names[st.variant]})`), h('button', { onclick: () => go(1) }, '▶'),
      h('span', { style: 'color:#888' }, '|'), stateBtn('idle', 'idle'), stateBtn('running', 'running'), stateBtn('down', 'server down'),
      h('span', { style: 'color:#888' }, '|'),
      h('button', { class: previewKeys.length ? 'on' : '', onclick: () => { preview(!previewKeys.length); renderBar() } }, 'grey preview'))
    document.body.append(bar)
  }
  const wait = setInterval(() => { if (unsafeWindow.pu && unsafeWindow.pu.nx) { clearInterval(wait); render() } }, 200)
})()
