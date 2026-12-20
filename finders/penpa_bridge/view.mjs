// The card itself: Solve, Log and Settings tabs. Where the fork's desk offers
// `addCard` it is one of the desk's side cards (#261), and the desk's title
// bar, drag, fold and close are its own. Elsewhere it floats over the page in
// the fork's card style, with a header that folds, drags and docks it (#256).
// The colours are the fork's desk variables, which turn dark with its theme;
// the fallbacks are the light theme's.

import { hasNativeTipDrag } from './tipdrag.mjs'
import { ACTIONS } from './card.mjs'

// The Windows link that starts the receiver's service
// (penpa-bridge-protocol.reg). penpa-bridge.user.js offers it too, for a page
// loaded with no receiver to serve this module.
const START_LINK = 'penpa-bridge://start'

const TABS = { solve: 'Solve', log: 'Log', settings: 'Settings' }

const CSS = `
#penpa-bridge-card { box-sizing: border-box; text-align: left; color: var(--ui-ink, #23262c); }
#penpa-bridge-card.pb-float { position: fixed; z-index: 900; width: 320px;
  background: var(--ui-card-fill, #fbfaf7);
  border: 1px solid var(--ui-card-edge, #cfc9bb); border-radius: var(--ui-radius-l, 10px);
  box-shadow: 0 2px 10px rgba(0,0,0,.3); font: 13px/1.35 var(--ui-font, system-ui, sans-serif); }
#penpa-bridge-card [hidden] { display: none !important; }
#penpa-bridge-card button, #penpa-bridge-card select, #penpa-bridge-card input { font: inherit; margin: 0;
  color: inherit; background: var(--ui-card-fill, #fbfaf7); border: 1px solid var(--ui-card-edge, #cfc9bb);
  border-radius: var(--ui-radius-s, 4px); padding: 4px 8px; box-sizing: border-box; }
#penpa-bridge-card button { cursor: pointer; width: auto; }
#penpa-bridge-card button:disabled { opacity: .4; cursor: default; }
#penpa-bridge-card .pb-head { display: flex; align-items: center; gap: 6px; height: 28px; padding: 0 6px;
  background: var(--ui-head-fill, #ece8de); border-radius: 9px 9px 0 0; cursor: move; user-select: none; }
#penpa-bridge-card .pb-head button { border-color: transparent; background: transparent; padding: 0 6px; }
#penpa-bridge-card .pb-title { flex: 1; font-size: 11px; font-weight: 700; letter-spacing: .06em;
  text-transform: uppercase; opacity: .75; }
.pb-spin { display: inline-block; box-sizing: border-box; width: 10px; height: 10px; margin-left: 6px;
  border: 2px solid var(--ui-accent-ring, #3b6fb6);
  border-top-color: transparent; border-radius: 50%; animation: pb-spin .8s linear infinite; }
.pb-spin[hidden] { display: none; }
@keyframes pb-spin { to { transform: rotate(360deg) } }
#penpa-bridge-card [role=tablist] { display: flex; border-bottom: 1px solid var(--ui-card-edge, #cfc9bb); }
#penpa-bridge-card [role=tab] { flex: 1; border: 0; border-bottom: 2px solid transparent; border-radius: 0; }
#penpa-bridge-card [role=tab][aria-selected=true] { border-bottom-color: var(--ui-accent-ring, #3b6fb6); font-weight: 700; }
#penpa-bridge-card [role=tabpanel] { padding-top: 10px; }
#penpa-bridge-card.pb-float [role=tabpanel] { padding: 10px; max-height: 60vh; overflow: auto; }
#penpa-bridge-card select { width: 100%; }
#penpa-bridge-card [role=status] { margin: 8px 0; white-space: pre-wrap; }
#penpa-bridge-card .pb-headline { font-size: 22px; font-weight: 700; }
#penpa-bridge-card .pb-stop { width: 100%; padding: 8px; font-weight: 700; }
#penpa-bridge-card .pb-find { width: 100%; padding: 8px; border-color: var(--ui-accent, #3b6fb6);
  background: var(--ui-accent, #3b6fb6); color: #fff; }
#penpa-bridge-card .pb-link { width: 100%; margin-top: 6px; }
#penpa-bridge-card input[type=text] { width: 100%; margin-top: 6px; }
#penpa-bridge-card .pb-dot { display: inline-block; width: 8px; height: 8px; margin-right: 6px; border-radius: 50%;
  background: var(--ui-bad, #c0392b); }
#penpa-bridge-card .pb-start { display: inline-block; margin-top: 8px; padding: 8px 12px; text-decoration: none;
  border-radius: var(--ui-radius-s, 4px); background: var(--ui-accent, #3b6fb6); color: #fff; }
#penpa-bridge-card .pb-row { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 6px; margin-top: 6px; }
#penpa-bridge-card article { border-left: 3px solid var(--ui-card-edge, #cfc9bb); padding: 2px 8px; margin: 0 0 8px; }
#penpa-bridge-card article div { white-space: pre-wrap; font-size: 12px; }
#penpa-bridge-card label { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin: 0 0 8px; }
#penpa-bridge-card input[type=number] { width: 6em; }
#penpa-bridge-card input[type=checkbox] { width: auto; }
`

// Build the card. `genres` maps a name to its page module, `picker` is
// genre_pick.mjs's, `title()` is the puzzle's title, `send(name, action)`
// resolves to a run, `stop()` cuts that run short, `clear()` removes the marks
// `linkFor(solved)` gives the solve link of a unique answer, and `reachable()`
// resolves once the receiver answers (card.mjs). `addCard` is
// the desk's (penpa-edit docs/ui/desk.js), absent where the card must float.
// Returns `refresh`, to call when the title or the puzzle may have changed, and
// `picked`, the genre chosen.
export function mountCard (document, { store, genres, picker, getPu, title, send, stop, clear, linkFor, reachable, addCard }) {
  const window = document.defaultView
  const el = (tag, props = {}, ...children) => {
    const node = Object.assign(document.createElement(tag), props)
    node.append(...children)
    return node
  }
  const button = (textContent, props) => el('button', { type: 'button', textContent, ...props })
  const runs = [] // newest first, for this page session
  let running = false
  let down = false // the receiver does not answer
  let solved // the last run's answer, when it was unique
  // The desk card's body, its place, fold and closing the desk's to keep.
  const slot = addCard?.({ id: 'penpa-bridge', title: 'Solver' })

  const fold = button('', { ariaLabel: 'fold' })
  const name = el('span', { className: 'pb-title' })
  const spin = el('span', { className: 'pb-spin', title: 'solving', hidden: true })
  const dock = button('⇥', { ariaLabel: 'dock right', title: 'dock right' })
  // Not a <header>: the fork's stylesheet places those itself.
  const header = el('div', { className: 'pb-head' }, fold, name, spin, dock)

  const select = el('select', { ariaLabel: 'genre' },
    new window.Option('(none)', ''),
    ...Object.entries(genres).map(([value, genre]) => new window.Option(genre.label, value)))
  const headline = el('div', { className: 'pb-headline' })
  const detail = el('div')
  const status = el('div', {}, headline, detail)
  status.setAttribute('role', 'status')
  const find = button(ACTIONS.find_all, { className: 'pb-find' })
  const check = button(ACTIONS.check, { title: 'counts to 2, writes nothing' })
  const showOne = button(ACTIONS.show_one, { title: 'grey preview, never held as truth' })
  const wipe = button('Clear marks', { title: 'removes every light-blue mark' })
  const actions = [find, check, showOne, wipe]
  const linked = button('Solve link', { className: 'pb-link', title: 'copies a link to solve, after a unique answer reached without marks' })
  const url = el('input', { type: 'text', readOnly: true, ariaLabel: 'solve link' })
  url.addEventListener('focus', () => url.select())
  const copied = el('div')
  const shown = el('div', { hidden: true }, url, copied)
  const buttons = el('div', {}, find, el('div', { className: 'pb-row' }, check, showOne, wipe), linked, shown)
  // Takes the buttons' place while a run is going.
  const halt = button('Stop', { className: 'pb-stop', title: 'ends the run; what it found is kept', hidden: true })
  const log = el('div')
  // Takes the Solve tab while the receiver is not there.
  const offer = el('div', { hidden: true },
    el('div', {}, el('span', { className: 'pb-dot' }), 'The solver is not running.'),
    el('a', { href: START_LINK, className: 'pb-start', textContent: 'Start server' }))
  const note = el('div') // what a lost run left to say
  offer.append(note)

  const number = (key, valid) => {
    const input = el('input', { type: 'number', min: '1', value: store.get(key) })
    input.addEventListener('change', () => {
      const value = Number(input.value)
      if (valid(value)) store.set(key, value)
      else input.value = store.get(key)
    })
    return input
  }
  const toggle = (key) => {
    const input = el('input', { type: 'checkbox', checked: store.get(key) })
    input.addEventListener('change', () => store.set(key, input.checked))
    return input
  }

  const panels = {
    solve: el('div', {}, select, status, buttons, halt, offer),
    log: el('div', {}, log),
    settings: el('div', {},
      el('label', {}, 'Networks up to', number('cap', (v) => Number.isInteger(v) && v > 0)),
      el('label', {}, 'Seconds per run', number('seconds', (v) => v > 0)),
      el('label', {}, 'Clear marks first', toggle('clearFirst')),
      // Nothing to set on a fork that picks a thermometer up by its tip itself.
      ...(hasNativeTipDrag(getPu()) ? [] : [el('label', {}, 'Thermometer tip-drag', toggle('tipDrag'))]))
  }
  const tabs = el('div')
  tabs.setAttribute('role', 'tablist')
  const tabButtons = Object.entries(TABS).map(([key, label]) => {
    panels[key].setAttribute('role', 'tabpanel')
    const tab = button(label, { onclick: () => { store.set('tab', key); render() } })
    tab.setAttribute('role', 'tab')
    tabs.append(tab)
    return [key, tab]
  })
  const body = el('div', {}, tabs, ...Object.values(panels))
  const card = el('div', { id: 'penpa-bridge-card', className: slot ? '' : 'pb-float' },
    el('style', { textContent: CSS }), ...(slot ? [body] : [header, body]))

  function place () {
    if (slot) return
    const at = store.get('place')
    const within = (value, max) => Math.max(0, Math.min(value, max))
    const top = within(at?.top ?? 160, window.innerHeight - 30)
    const docked = store.get('docked')
    card.style.top = `${top}px`
    card.style.right = docked ? '0' : at ? 'auto' : '24px'
    card.style.left = docked || !at ? 'auto' : `${within(at.left, window.innerWidth - 60)}px`
    dock.ariaPressed = String(docked)
  }

  function render () {
    const folded = !slot && store.get('folded')
    fold.textContent = folded ? '▶' : '▼'
    fold.ariaExpanded = String(!folded)
    body.hidden = folded
    const open = Object.hasOwn(TABS, store.get('tab')) ? store.get('tab') : 'solve'
    for (const [key, tab] of tabButtons) {
      tab.ariaSelected = String(key === open)
      panels[key].hidden = key !== open
    }
    spin.hidden = !running
    select.hidden = status.hidden = down
    buttons.hidden = running || down
    halt.hidden = !running
    offer.hidden = !down
    place()
    refresh()
  }

  function refresh () {
    const picked = picker.pick(title(), getPu())
    if (select.value !== picked) select.value = picked
    name.textContent = genres[picked]?.title ?? 'Solver'
    for (const action of actions) action.disabled = running || !picked || !getPu()
    linked.disabled = running || !picked || !getPu() || !solved
  }

  function showRuns () {
    log.replaceChildren(...runs.map((run) => el('article', {},
      el('b', { textContent: run.action }),
      el('div', { textContent: `${run.at} · ${run.seconds}s · marks: ${run.marks}` }),
      el('div', { textContent: [run.headline, ...run.lines].join('\n') }))))
  }

  const say = (run) => {
    headline.textContent = run.headline
    detail.textContent = run.lines.join('\n')
  }
  for (const [pressed, action] of [[find, 'find_all'], [check, 'check'], [showOne, 'show_one']]) {
    pressed.addEventListener('click', async () => {
      running = true
      solved = undefined
      shown.hidden = true
      // While it runs the card names the action and counts its seconds.
      const started = Date.now()
      const tick = () => say({ headline: ACTIONS[action], lines: [`${Math.floor((Date.now() - started) / 1000)}s`] })
      tick()
      const ticking = window.setInterval(tick, 250)
      render()
      const at = new Date().toLocaleTimeString()
      let run
      try {
        run = await send(select.value, action)
      } catch (error) {
        run = { action: ACTIONS[action], headline: 'Error', lines: [`error: ${error.message}`], marks: 'unknown', seconds: 0 }
      }
      window.clearInterval(ticking)
      say(run)
      solved = run.solved
      runs.unshift({ ...run, at })
      showRuns()
      running = false
      halt.textContent = 'Stop'
      down = Boolean(run.down)
      render()
      if (!down) return
      note.textContent = run.undo ?? ''
      await reachable()
      down = false
      say({ headline: '', lines: run.undo ? [run.undo] : [] })
      render()
    })
  }
  halt.addEventListener('click', async () => {
    try {
      await stop()
    } catch (error) {
      // In the button: the status is rewritten as the seconds count.
      halt.textContent = `Stop failed: ${error.message}. Try again`
    }
  })
  wipe.addEventListener('click', () => say(clear()))
  linked.addEventListener('click', async () => {
    url.value = ''
    let made
    try {
      made = linkFor(solved)
    } catch (error) {
      made = { refused: `error: ${error.message}` }
    }
    shown.hidden = false
    url.hidden = !made.link
    if (!made.link) {
      copied.textContent = made.refused
      return
    }
    url.value = made.link
    try {
      await window.navigator.clipboard.writeText(made.link)
      copied.textContent = 'copied'
    } catch {
      copied.textContent = 'not copied: copy it from the box'
    }
  })
  select.addEventListener('change', () => {
    picker.choose(select.value, title(), getPu())
    solved = undefined
    shown.hidden = true
    refresh()
  })
  fold.addEventListener('click', () => { store.set('folded', !store.get('folded')); render() })
  dock.addEventListener('click', () => { store.set('docked', !store.get('docked')); render() })
  header.addEventListener('mousedown', (press) => {
    if (press.button !== 0 || press.target.closest('button')) return
    press.preventDefault()
    const box = card.getBoundingClientRect()
    const move = (event) => {
      store.set('docked', false)
      store.set('place', { left: event.clientX - press.clientX + box.left, top: event.clientY - press.clientY + box.top })
      place()
    }
    const up = () => {
      window.removeEventListener('mousemove', move, true)
      window.removeEventListener('mouseup', up, true)
    }
    window.addEventListener('mousemove', move, true)
    window.addEventListener('mouseup', up, true)
  })
  // Penpa+ reads keys from the document: typing in a field stays in the card.
  for (const type of ['keydown', 'keyup']) {
    card.addEventListener(type, (event) => {
      if (event.target.matches('input, select')) event.stopPropagation()
    })
  }
  // A clicked button hands the keyboard back, so Penpa+'s keys go on working.
  card.addEventListener('click', (event) => {
    if (event.detail > 0) event.target.closest('button')?.blur()
  })
  window.addEventListener('resize', place)

  if (slot) {
    slot.append(card)
    // In the desk's title bar, so it shows while the card is folded.
    slot.parentElement.querySelector('h2').append(spin)
  } else {
    document.body.append(card)
  }
  render()
  return { refresh, picked: () => select.value }
}
