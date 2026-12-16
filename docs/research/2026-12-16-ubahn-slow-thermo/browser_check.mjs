// Usage adds --givens FILE (numbers set before the send).
// Run the loader ubahn-bridge.user.js (which fetches ubahn-bridge.js from the
// server) on the live Penpa+ page against a running
// bridge_server.py (2026-12-16). Opens the empty board with the userscript
// loaded, drags one thermometer with the mouse in the page's own thermometer
// tool, then, with --back, presses on its tip and drags back along the given
// cells (the userscript's tip patch), presses Alt+Q, and prints what the page
// stored and what the answer drew. Tampermonkey's two grants are stood in
// for: unsafeWindow is the page, GM_xmlhttpRequest a fetch from Node.
//
//   PAGE=https://chinstrap45.github.io/penpa-edit/ NODE_PATH=~/src/penpa-edit/node_modules \
//     node browser_check.mjs LINKFILE CELLS [--back CELLS] [--key q|r] [--shot FILE]
//
// CELLS: Penpa+ cell indices, comma separated; the thermometer's bulb first,
// and for --back its tip first.

import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
const require = createRequire(path.join(process.env.NODE_PATH || '.', 'x.js'))
const { chromium } = require('playwright')

const [linkFile, cellsArg, ...rest] = process.argv.slice(2)
const flag = (name) => (rest.includes(name) ? rest[rest.indexOf(name) + 1] : null)
const shot = flag('--shot')
const back = flag('--back') ? flag('--back').split(',').map(Number) : null
const upstream = 'https://swaroopg92.github.io/penpa-edit/'
const link = fs.readFileSync(linkFile, 'utf8').trim().replace(upstream, process.env.PAGE || upstream)
const cells = cellsArg.split(',').map(Number)
const script = fs.readFileSync(new URL('./ubahn-bridge.user.js', import.meta.url), 'utf8')

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1300, height: 1000 } })
const problems = []
page.on('pageerror', (e) => problems.push(String(e)))
await page.exposeFunction('__gm', async (method, url, data) => {
  const res = await fetch(url, method === 'POST' ? { method, body: data, headers: { 'Content-Type': 'application/json' } } : { method })
  return { status: res.status, responseText: await res.text() }
})
await page.goto(link, { waitUntil: 'networkidle', timeout: 60000 })
await page.waitForFunction(() => typeof pu !== 'undefined' && pu.point && pu.nx, null, { timeout: 60000 })
await page.waitForTimeout(500)
// The fork's first-visit welcome dialog covers the board.
const welcome = page.getByRole('button', { name: 'Start setting' })
if (await welcome.isVisible().catch(() => false)) await welcome.click()

// --cap N: the panel's network cap, set as Chris's field would keep it.
if (flag('--cap')) await page.evaluate((cap) => localStorage.setItem('ubahn-bridge-limits', JSON.stringify({ cap, seconds: 20 })), Number(flag('--cap')))
await page.evaluate((src) => {
  window.unsafeWindow = window
  window.GM_xmlhttpRequest = (o) => window.__gm(o.method, o.url, o.data).then(o.onload, o.onerror)
  // eslint-disable-next-line no-new-func
  new Function(src)()
}, script)
await page.waitForFunction(() => pu.__tipPatched === true)

// The upstream edit page drops the link's own tool: pick it as a click would.
await page.evaluate(() => { pu.mode_qa('pu_q'); pu.mode_set('special'); pu.submode_check('sub_specialthermo') })

async function drag (ids) {
  const box = await page.locator('#canvas').boundingBox()
  const pts = await page.evaluate((ids) => ids.map((i) => [pu.point[i].x, pu.point[i].y]), ids)
  await page.mouse.move(box.x + pts[0][0], box.y + pts[0][1])
  await page.mouse.down()
  for (const [x, y] of pts.slice(1)) await page.mouse.move(box.x + x, box.y + y, { steps: 4 })
  await page.mouse.up()
  await page.waitForTimeout(300)
}
await drag(cells)
const drawn = await page.evaluate(() => JSON.parse(JSON.stringify(pu.pu_q.thermo)))
if (back) await drag(back)
// --givens FILE: a JSON object of question-layer numbers ({index: [text, style, size]}) set before the send.
if (flag('--givens')) {
  const givens = JSON.parse(fs.readFileSync(flag('--givens'), 'utf8'))
  await page.evaluate((g) => { Object.assign(pu.pu_q.number, g); pu.redraw() }, givens)
}

await page.keyboard.press(flag('--key') === 'r' ? 'Alt+r' : 'Alt+q')
await page.waitForFunction(() => {
  const t = document.body.innerText
  return t.includes('networks:') || t.includes('error') || t.includes('no answer') || t.includes('no network')
}, null, { timeout: 120000 })

const state = await page.evaluate(() => ({
  thermoQ: pu.pu_q.thermo,
  undoSteps: pu.pu_q.command_undo.__a.length,
  drawnNumbers: Object.keys(pu.pu_a.number).length,
  drawnLines: Object.keys(pu.pu_a.line).length,
  panel: [...document.querySelectorAll('div')].map((d) => d.innerText).filter((t) => t.startsWith('U-Bahn: solve'))[0],
  panelTextColour: [...document.querySelectorAll('div')].filter((d) => d.innerText.startsWith('networks') || d.innerText.startsWith('no network')).map((d) => getComputedStyle(d).color)[0]
}))
// The answer's marks live in the Problem layer in light blue (style 8, line 9):
// a second send must not read them as givens, and one undo removes them all.
const marks = () => page.evaluate(() => ({
  numbers: Object.values(pu.pu_q.number).filter((v) => v[1] === 8).length,
  lines: Object.values(pu.pu_q.line).filter((v) => v === 9).length
}))
const marksAfterSend = await marks()
if (shot) await page.screenshot({ path: shot }) // the first answer, drawn
await page.evaluate(() => { document.body.dataset.before = document.body.innerText })
await page.keyboard.press(flag('--key') === 'r' ? 'Alt+r' : 'Alt+q')
await page.waitForFunction(() => document.body.innerText !== document.body.dataset.before, null, { timeout: 120000 })
await page.waitForTimeout(300)
const secondPanel = await page.evaluate(() => [...document.querySelectorAll('div')].map((d) => d.innerText).filter((t) => t.startsWith('networks') || t.startsWith('no network'))[0])
const marksAfterSecond = await marks()
await page.evaluate(() => { pu.mode_qa('pu_q'); pu.undo() })
const marksAfterUndo = await marks() // the first answer's marks, back
const thermoAfterUndo = await page.evaluate(() => pu.pu_q.thermo.filter((t) => t.length).length)
await page.evaluate(() => { pu.undo() })
const marksAfterSecondUndo = await marks() // none: the first answer undone
const thermoAfterSecondUndo = await page.evaluate(() => pu.pu_q.thermo.filter((t) => t.length).length)
console.log(JSON.stringify({ afterFirstDrag: drawn, ...state, marksAfterSend, secondPanel, marksAfterSecond, marksAfterUndo, thermoAfterUndo, marksAfterSecondUndo, thermoAfterSecondUndo }, null, 1))
console.log('page errors:', problems.length ? problems : 'none')
await browser.close()
