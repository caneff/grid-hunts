// The card in real Penpa+ (#255, #256, #261), run by test_card.py, which serves the
// fork's docs/ at the pinned commit (PAGE_URL), at the one before the desk's
// addCard (FLOATING_URL), and starts the receiver (BRIDGE_URL). The loader is
// run in the page as Tampermonkey would run it, and everything is then done
// through the page: the card's controls and Penpa+'s own undo key.

/* global pu, create_newboard */
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import { createRequire } from 'node:module'
import test from 'node:test'

const { PAGE_URL, FLOATING_URL, BRIDGE_URL, INSTALL, MODULES, DOWN_PORT, PYTHON, SERVER_LOG } = process.env
// Not an `import`: MODULES may be the primary checkout's node_modules.
const { chromium } = createRequire(`${MODULES}/`)('playwright')
const here = (name) => fs.readFileSync(new URL(name, import.meta.url), 'utf8')

// The empty 8x8 setting board, on the served copy of the fork.
const hash = new URL(here('fixtures/empty-8x8.txt').trim()).hash
const loaderFor = (url) => here('penpa-bridge.user.js').replace('http://localhost:8765', url)
const loader = loaderFor(BRIDGE_URL)

// Every number of a 2x2 loop in the top-left corner (rows and columns 1 and 2
// hold 2 turns each, all else 0), but for row 3's cross and turn numbers,
// which the answer must then force to 0.
const NX0 = 16
const GIVENS = {}
for (const [strip, offset] of [['cross', 2], ['branch', 3], ['straight', 4], ['turn', 5]]) {
  for (let at = 0; at < 8; at++) {
    const value = [strip === 'turn' && at < 2 ? '2' : '0', 1, '1']
    if (!(at === 2 && (strip === 'cross' || strip === 'turn'))) GIVENS[offset + (6 + at) * NX0] = value
    GIVENS[6 + at + offset * NX0] = value
  }
}

const marks = (page) => page.evaluate(() => ({
  numbers: Object.values(pu.pu_q.number).filter((v) => v[1] === 8).map((v) => v[0]),
  lines: Object.values(pu.pu_q.line).filter((v) => v === 9).length
}))

// A new page on the setting board, with the card loaded, or the loader given
// to `open`.
async function withPage (run, open = load, url = PAGE_URL) {
  let browser
  try {
    browser = await chromium.launch()
  } catch (error) {
    throw new Error(`no browser for Playwright; install it once with: ${INSTALL}\n${error.message}`)
  }
  try {
    const page = await browser.newPage({ viewport: { width: 1300, height: 1000 } })
    const problems = []
    page.on('pageerror', (error) => problems.push(error.message))
    // Nothing off this box: the gate downloads nothing.
    await page.route((url) => !['127.0.0.1', 'localhost'].includes(url.hostname), (route) => route.abort())
    await page.goto(`${url}index.html${hash}`)
    await open(page)
    await run(page)
    assert.deepEqual(problems, [])
  } finally {
    await browser.close()
  }
}

async function ready (page) {
  await page.waitForFunction(() => typeof pu !== 'undefined' && pu.point && pu.point.length > 0)
  const welcome = page.getByRole('button', { name: 'Start setting' })
  if (await welcome.isVisible()) await welcome.click()
}

async function load (page) {
  await ready(page)
  await page.addScriptTag({ content: loader })
  // Not 'visible': a folded or closed desk card hides it.
  await page.locator('#penpa-bridge-card').waitFor({ state: 'attached' })
}

// The puzzle's title, where Penpa+ keeps it.
const retitle = (page, title) => page.evaluate((title) => { document.getElementById('saveinfotitle').value = title }, title)

const cardOf = (page) => {
  const card = page.locator('#penpa-bridge-card')
  return {
    card,
    find: card.getByRole('button', { name: 'Find all + candidates' }),
    status: card.getByRole('status'),
    genre: card.getByRole('combobox', { name: 'genre' }),
    tab: (name) => card.getByRole('tab', { name }),
    findAll: () => press(page, 'Find all + candidates')
  }
}

test('find all writes light-blue marks, one undo removes them, the next reads them', () => withPage(async (page) => {
  await page.evaluate((givens) => { Object.assign(pu.pu_q.number, givens); pu.redraw() }, GIVENS)
  await retitle(page, 'A U-Bahn')
  const { findAll, status } = cardOf(page)
  const written = { numbers: ['0', '0'], lines: 4 }

  assert.match(await findAll(), /^1 network\nevery network found\nunique!/)
  assert.deepEqual(await marks(page), written)
  await page.keyboard.press('Control+z')
  assert.deepEqual(await marks(page), { numbers: [], lines: 0 }, 'one undo takes back the answer')
  const givens = await page.evaluate(() => Object.keys(pu.pu_q.number).length)
  assert.equal(givens, Object.keys(GIVENS).length, 'and nothing else')

  await findAll()
  const second = await findAll()
  assert.match(second, /based on the light-blue marks \(2 cells, 4 lines\)/)
  assert.deepEqual(await marks(page), written)
  assert.ok(await status.isVisible())
}))

test('with no U-Bahn in the title the buttons are off until a genre is chosen', () => withPage(async (page) => {
  const { find, genre, card } = cardOf(page)
  await retitle(page, 'Sudoku')
  await card.locator('button.pb-find:disabled').waitFor()
  assert.equal(await genre.inputValue(), '')
  await retitle(page, 'My U-Bahn')
  await card.locator('button.pb-find:not([disabled])').waitFor()
  assert.equal(await genre.inputValue(), 'ubahn-slow-thermo')
  await retitle(page, 'Sudoku')
  await card.locator('button.pb-find:disabled').waitFor()
  await genre.selectOption('ubahn-slow-thermo')
  assert.ok(await find.isEnabled())
  await retitle(page, 'Another')
  await card.locator('button.pb-find:disabled').waitFor()
  await retitle(page, 'Sudoku')
  await card.locator('button.pb-find:not([disabled])').waitFor()
}))

test('tabs switch, settings reach the receiver, the log lists runs newest first', () => withPage(async (page) => {
  await retitle(page, 'U-Bahn')
  const { card, tab, find, findAll } = cardOf(page)
  const cap = card.getByRole('spinbutton', { name: 'Networks up to' })
  const seconds = card.getByRole('spinbutton', { name: 'Seconds per run' })
  assert.ok(await find.isVisible())
  assert.equal(await cap.isVisible(), false)
  await tab('Settings').click()
  assert.equal(await find.isVisible(), false)
  assert.equal(await cap.inputValue(), '50')
  assert.equal(await seconds.inputValue(), '20')
  await page.evaluate(() => { window.keys = 0; document.addEventListener('keydown', () => window.keys++) })
  await cap.fill('')
  await cap.pressSequentially('7')
  await cap.press('Tab')
  assert.equal(await page.evaluate(() => window.keys), 0, "Penpa+'s keys see no typing")
  await seconds.fill('9')
  await seconds.blur()
  await cap.fill('0')
  await cap.blur()
  assert.equal(await cap.inputValue(), '7', 'a cap of 0 is not taken')

  await tab('Solve').click()
  const sent = page.waitForRequest((request) => request.url().endsWith('/solve'))
  assert.match(await findAll(), /^7\+ networks\nstopped at the cap of 7\n/)
  const body = (await sent).postDataJSON()
  assert.deepEqual([body.cap, body.seconds], [7, 9])
  await findAll()

  await tab('Log').click()
  const runs = await card.locator('article').allInnerTexts()
  assert.equal(runs.length, 2)
  assert.match(runs[0], /based on the light-blue marks/)
  assert.doesNotMatch(runs[1], /light-blue/)
  assert.match(runs[1], /Find all \+ candidates\n.* · [\d.]+s · marks: none\n7\+ networks/)
}))

test('with no addCard the card floats, drags, docks and folds, and keeps all that over a reload', () => withPage(async (page) => {
  const { card, tab } = cardOf(page)
  const header = card.locator('.pb-head')
  const [outer, head] = [await card.boundingBox(), await header.boundingBox()]
  assert.deepEqual([head.x, head.y, head.width], [outer.x + 1, outer.y + 1, outer.width - 2], 'the header tops the card')
  const drag = async (dx, dy) => {
    const box = await header.boundingBox()
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
    await page.mouse.down()
    await page.mouse.move(box.x + box.width / 2 + dx, box.y + box.height / 2 + dy, { steps: 4 })
    await page.mouse.up()
  }
  await tab('Log').click()
  const start = await card.boundingBox()
  await drag(-300, 100)
  const dragged = await card.boundingBox()
  assert.deepEqual([dragged.x, dragged.y], [start.x - 300, start.y + 100])

  await card.getByRole('button', { name: 'dock right' }).click()
  await card.getByRole('button', { name: 'fold' }).click()
  const right = () => card.evaluate((node) => window.innerWidth - node.getBoundingClientRect().right)
  assert.equal(await right(), 0)
  assert.equal(await tab('Log').isVisible(), false)

  await page.reload()
  await load(page)
  assert.equal(await right(), 0)
  assert.equal((await card.boundingBox()).y, dragged.y)
  assert.equal(await tab('Log').isVisible(), false, 'still folded')
  await card.getByRole('button', { name: 'fold' }).click()
  assert.equal(await tab('Log').getAttribute('aria-selected'), 'true')
  await card.getByRole('button', { name: 'dock right' }).click()
  assert.equal((await card.boundingBox()).x, dragged.x, 'undocked, back where it was')
}, load, FLOATING_URL))

// The side column the card's desk card is in.
const columnOf = (card) => card.evaluate((node) => node.closest('.ui-column')?.classList.contains('ui-column-left') ? 'left'
  : node.closest('.ui-column-right') ? 'right' : 'none')

test('with addCard the card is a desk card that moves, folds and closes like one, over a reload', () => withPage(async (page) => {
  const { card, tab } = cardOf(page)
  const desk = page.locator('section', { has: card })
  const head = desk.locator('.ui-head')
  assert.equal(await columnOf(card), 'right')
  assert.equal(await desk.getAttribute('aria-label'), 'Solver')
  assert.equal(await card.getByRole('button', { name: /dock right|fold/ }).count(), 0, "no header of the card's own")

  // The desk lays out its cards after the page loads; a press measured before that lands where the card was. Wait until
  // the title stops moving between two looks.
  await page.waitForFunction(() => {
    const now = JSON.stringify(document.querySelector('.ui-column-right .ui-head h2')?.getBoundingClientRect())
    const same = window.deskHeadSeen === now
    window.deskHeadSeen = now
    return same
  }, null, { polling: 300 })
  const from = await head.locator('h2').boundingBox()
  const to = await page.locator('.ui-column-left').boundingBox()
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2)
  await page.mouse.down()
  await page.mouse.move(to.x + to.width / 2, to.y + to.height - 20, { steps: 8 })
  await page.mouse.up()
  assert.equal(await columnOf(card), 'left')
  await desk.getByRole('button', { name: 'Fold Solver card' }).click()
  assert.equal(await tab('Solve').isVisible(), false)

  await page.reload()
  await load(page)
  assert.equal(await columnOf(card), 'left')
  assert.equal(await tab('Solve').isVisible(), false, 'still folded')
  await desk.getByRole('button', { name: 'Unfold Solver card' }).click()
  assert.ok(await tab('Solve').isVisible())

  await desk.getByRole('button', { name: 'Close Solver card' }).click()
  assert.equal(await desk.isVisible(), false)
  await page.getByRole('button', { name: 'Cards' }).click()
  await page.getByRole('menuitemcheckbox', { name: 'Solver' }).click()
  assert.ok(await desk.isVisible())

  // Folded while floating, on a page from before addCard: the desk card has no
  // fold button of its own to open it with.
  await page.evaluate(() => window.localStorage.setItem('penpa-bridge', JSON.stringify({ folded: true })))
  await page.reload()
  await load(page)
  assert.ok(await tab('Solve').isVisible())
}))

// Tampermonkey runs the loader when the document is parsed, which may be
// before the page's own scripts, desk.js among them, have come.
test('the card waits for a desk that comes after the loader', () => withPage(async (page) => {
  await ready(page)
  await page.locator('section #penpa-bridge-card').waitFor({ timeout: 10000 })
}, async (page) => {
  await page.route('**/ui/desk.js*', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 1500))
    await route.fallback()
  })
  await page.addInitScript((content) => document.addEventListener('DOMContentLoaded', () => {
    document.head.append(Object.assign(document.createElement('script'), { textContent: content }))
  }), loader)
  await page.reload()
}))

// On the page with no pick-up of its own (the floating pin: neither re_specialpickup nor a Set of checks).
test('a press on a thermometer\'s tip reopens it, unless the setting is off', () => withPage(async (page) => {
  const { card, tab } = cardOf(page)
  await page.waitForFunction(() => pu.tipDragPatched)
  const press = () => page.evaluate(() => {
    pu.mode.qa = 'pu_q'
    pu.pu_q.thermo = [[102, 103]]
    pu.re_specialdown(103, 'thermo')
    return pu.pu_q.thermo.length
  })
  assert.equal(await press(), 1)
  await tab('Settings').click()
  await card.getByRole('checkbox', { name: 'Thermometer tip-drag' }).uncheck()
  assert.equal(await press(), 2)
}, load, FLOATING_URL))

test('a page with the fork\'s own tip pick-up is left alone', () => withPage(async (page) => {
  const { card } = cardOf(page)
  assert.equal(await page.evaluate(() => typeof pu.re_specialpickup), 'function')
  await page.waitForTimeout(2500) // the card patches from an interval
  assert.equal(await page.evaluate(() => Boolean(pu.tipDragPatched)), false)
  await card.getByRole('tab', { name: 'Settings' }).click()
  assert.equal(await card.getByRole('checkbox', { name: 'Thermometer tip-drag' }).count(), 0, 'its setting does nothing, so it is not offered')
}))

// Every line of the Problem layer as its style, sorted.
const styles = (page) => page.evaluate(() => Object.values(pu.pu_q.line).sort())

// Press a button that solves and return what the card then says.
async function press (page, name) {
  const { card, status } = cardOf(page)
  const before = await card.locator('article').count()
  await card.getByRole('button', { name }).click()
  await card.locator('article').nth(before).waitFor({ state: 'attached' })
  return status.innerText()
}

const setUp = async (page) => {
  await page.evaluate((givens) => { Object.assign(pu.pu_q.number, givens); pu.redraw() }, GIVENS)
  await retitle(page, 'A U-Bahn')
}

test('check writes nothing', () => withPage(async (page) => {
  await setUp(page)
  const before = await page.evaluate(() => JSON.stringify([pu.pu_q, pu.pu_a]))
  assert.match(await press(page, 'Check'), /^Unique\n/)
  assert.equal(await page.evaluate(() => JSON.stringify([pu.pu_q, pu.pu_a])), before)
}))

test('show one draws grey lines, never sent, that find all removes', () => withPage(async (page) => {
  await setUp(page)
  const saved = await page.evaluate(() => pu.maketext())
  assert.match(await press(page, 'Show one network'), /^One network\n/)
  assert.equal(await page.evaluate(() => pu.maketext()), saved, 'a link never carries the preview')
  assert.deepEqual(await marks(page), { numbers: [], lines: 0 })
  assert.deepEqual(await styles(page), [5, 5, 5, 5])
  const sent = page.waitForRequest((request) => request.url().endsWith('/solve'))
  await press(page, 'Find all + candidates')
  assert.deepEqual((await sent).postDataJSON().board.mark_lines, [])
  assert.deepEqual(await styles(page), [9, 9, 9, 9])
}))

test('clear removes every light-blue mark and the preview, and one undo restores the marks', () => withPage(async (page) => {
  await setUp(page)
  const { card, status } = cardOf(page)
  await press(page, 'Find all + candidates')
  await page.evaluate(() => { delete pu.pu_q.line[Object.keys(pu.pu_q.line)[0]]; pu.redraw() })
  await press(page, 'Show one network')
  assert.deepEqual(await styles(page), [5, 9, 9, 9])
  await card.getByRole('button', { name: 'Clear marks' }).click()
  assert.match(await status.innerText(), /^Marks cleared\nremoved: 2 cells, 3 lines/)
  assert.deepEqual(await marks(page), { numbers: [], lines: 0 })
  assert.deepEqual(await styles(page), [])
  await page.keyboard.press('Control+z')
  assert.deepEqual(await marks(page), { numbers: ['0', '0'], lines: 3 })
}))

test('with clear marks first on, find all ignores old marks and one undo restores them', () => withPage(async (page) => {
  await setUp(page)
  const { card, tab } = cardOf(page)
  // A wrong mark: held as truth it would clash, row 3's cross being 0.
  const old = await page.evaluate((key) => { pu.pu_q.number[key] = ['4', 8, '1']; pu.redraw(); return key }, 2 + 8 * NX0)
  await tab('Settings').click()
  await card.getByRole('checkbox', { name: 'Clear marks first' }).check()
  await tab('Solve').click()
  assert.match(await press(page, 'Find all + candidates'), /^1 network\n/)
  assert.deepEqual(await marks(page), { numbers: ['0', '0'], lines: 4 })
  await page.keyboard.press('Control+z')
  assert.deepEqual(await marks(page), { numbers: ['4'], lines: 0 })
  assert.equal(await page.evaluate((key) => pu.pu_q.number[key][0], old), '4')
}))

test('stop replaces the buttons while a run goes, and writes what was found', () => withPage(async (page) => {
  await retitle(page, 'U-Bahn')
  const { card, tab, find, status } = cardOf(page)
  const stop = card.getByRole('button', { name: 'Stop' })
  await tab('Settings').click()
  await card.getByRole('spinbutton', { name: 'Networks up to' }).fill('10000000')
  await card.getByRole('spinbutton', { name: 'Seconds per run' }).fill('60')
  await card.getByRole('spinbutton', { name: 'Seconds per run' }).blur()
  await tab('Solve').click()
  assert.equal(await stop.isVisible(), false)
  await find.click()
  await stop.waitFor()
  for (const name of ['Find all + candidates', 'Check', 'Show one network', 'Clear marks']) {
    assert.equal(await card.getByRole('button', { name }).isVisible(), false, `${name} is hidden`)
  }
  await page.waitForTimeout(1200)
  assert.match(await status.innerText(), /^Find all \+ candidates\s+[1-9]s$/, 'the action and its seconds')
  assert.ok(await page.locator('section', { has: card }).locator('.ui-head').getByTitle('solving').isVisible(), 'in the desk card\'s head')
  await stop.click()
  await card.locator('article').first().waitFor({ state: 'attached', timeout: 20000 })
  assert.match(await status.innerText(), /^\d+\+ networks\nstopped by Stop\n/)
  assert.ok((await marks(page)).numbers.length > 0)
  assert.ok(await find.isVisible())
  assert.equal(await stop.isVisible(), false)
  await tab('Log').click()
  assert.match(await card.locator('article').innerText(), /stopped by Stop/)
}))

// A receiver on the port nothing else is given.
function startReceiver () {
  const receiver = spawn(PYTHON, [new URL('bridge_server.py', import.meta.url).pathname,
    '--port', DOWN_PORT, '--log', SERVER_LOG], { stdio: ['ignore', 'pipe', 'inherit'] })
  return new Promise((resolve, reject) => {
    receiver.stdout.once('data', () => resolve(receiver))
    receiver.once('exit', (code) => reject(new Error(`the receiver exited ${code}`)))
  })
}

const exited = (receiver) => new Promise((resolve) => { receiver.once('exit', resolve); receiver.kill() })

// The links pressed that leave for another program: Chrome's own navigation
// to them.
async function opened (page) {
  const links = []
  const devtools = await page.context().newCDPSession(page)
  await devtools.send('Page.enable')
  devtools.on('Page.frameRequestedNavigation', ({ url }) => links.push(url))
  return links
}

test('with no receiver the card offers Start server and comes back when one answers', () => withPage(async (page) => {
  const links = await opened(page)
  await page.addScriptTag({ content: loaderFor(`http://localhost:${DOWN_PORT}`) })
  const offer = page.getByText('The solver is not running.')
  const start = page.getByRole('link', { name: 'Start server' })
  const card = page.locator('#penpa-bridge-card')
  await offer.waitFor()
  await start.click()
  await page.waitForTimeout(200)
  assert.deepEqual(links, ['penpa-bridge://start'])
  assert.equal(await card.count(), 0)
  await page.evaluate(() => { window.stayed = true })

  let receiver = await startReceiver()
  try {
    const find = card.getByRole('button', { name: 'Find all + candidates' })
    await find.waitFor()
    assert.equal(await page.locator('#penpa-bridge-down').count(), 0)

    // The receiver goes away under a loaded card, as its idle exit does.
    await exited(receiver)
    await retitle(page, 'U-Bahn')
    await find.click()
    await offer.waitFor()
    assert.equal(await find.isVisible(), false)
    await start.click()
    await page.waitForTimeout(200)
    assert.deepEqual(links, ['penpa-bridge://start', 'penpa-bridge://start'])

    receiver = await startReceiver()
    await find.waitFor()
    assert.equal(await offer.isVisible(), false)
    assert.equal(await card.getByRole('status').innerText(), '', 'back to idle')
    assert.match(await press(page, 'Check'), /^Not unique/)
    assert.equal(await page.evaluate(() => window.stayed), true, 'no reload')
  } finally {
    receiver.kill()
  }
}, ready))

test('the offer closes with its × for the page visit and the card still loads when a receiver answers', () => withPage(async (page) => {
  await page.addScriptTag({ content: loaderFor(`http://localhost:${DOWN_PORT}`) })
  const offer = page.locator('#penpa-bridge-down')
  await offer.waitFor()
  await offer.getByRole('button', { name: 'Close' }).click()
  assert.equal(await offer.count(), 0)
  await page.waitForTimeout(2500)
  assert.equal(await offer.count(), 0, 'the next check does not bring it back')

  const receiver = await startReceiver()
  try {
    await page.locator('#penpa-bridge-card').getByRole('button', { name: 'Find all + candidates' }).waitFor()
  } finally {
    receiver.kill()
  }
}, ready))

test('the solve link opens with no marks, takes the network as its answer and leaves the board', () => withPage(async (page) => {
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
  await setUp(page)
  const { card } = cardOf(page)
  const button = card.getByRole('button', { name: 'Solve link' })
  assert.equal(await button.isDisabled(), true, 'no answer yet')
  // A mark typed by hand, before the card has run or linked anything.
  const [plain, marked] = await page.evaluate(() => {
    const plain = pu.maketext_solve()
    pu.pu_q.line['102,103'] = 9
    const marked = pu.maketext_solve()
    delete pu.pu_q.line['102,103']
    return [plain, marked]
  })
  assert.equal(marked, plain, 'a solve link drops it from the start')
  // New grid replaces `pu`: the card guards the new one too.
  await page.evaluate(() => create_newboard())
  await page.waitForTimeout(1200)
  const [fresh, dropped] = await page.evaluate(() => {
    const fresh = pu.maketext_solve()
    pu.pu_q.line[Object.keys(pu.frame)[0]] = 9
    return [fresh, pu.maketext_solve()]
  })
  assert.equal(dropped, fresh, 'and on a new grid')
  await page.reload()
  await load(page)
  await setUp(page)
  assert.match(await press(page, 'Find all + candidates'), /^1 network\n/)
  const network = await page.evaluate(() => Object.keys(pu.pu_q.line).filter((k) => pu.pu_q.line[k] === 9))
  assert.equal(network.length, 4)
  const state = () => page.evaluate(() => JSON.stringify([pu.pu_q, pu.pu_a, pu.multisolution,
    [...document.querySelectorAll('#answersetting input')].map((box) => box.checked)]))
  const before = await state()
  await button.click()
  await card.getByText('copied', { exact: true }).waitFor()
  const link = await card.getByRole('textbox', { name: 'solve link' }).inputValue()
  assert.equal(await page.evaluate(() => window.navigator.clipboard.readText()), link)
  assert.match(link, /#m=solve&p=.+&a=/)
  assert.equal(await state(), before, 'the board, its history and its answer check are as they were')

  // Penpa+'s own Share links, made while the marks are on the board.
  const shared = await page.evaluate(() => [pu.maketext_solve(), pu.maketext_compsolve(), pu.maketext_replay(), pu.maketext_solve_solution(), pu.maketext()])
  assert.equal(await state(), before)

  const solving = await page.context().browser().newPage()
  const open = async (address) => {
    await solving.goto('about:blank')
    await solving.goto(`${PAGE_URL}index.html${new URL(address).hash}`)
    await solving.waitForFunction(() => typeof pu !== 'undefined' && pu.point && pu.point.length > 0)
  }
  for (const address of shared.slice(0, 4)) {
    await open(address)
    assert.deepEqual(await marks(solving), { numbers: [], lines: 0 }, address)
  }
  await open(shared[4])
  assert.deepEqual(await marks(solving), { numbers: ['0', '0'], lines: 4 }, 'the edit link keeps them')

  await open(link)
  assert.equal(await solving.evaluate(() => pu.mmode), 'solve')
  assert.deepEqual(await marks(solving), { numbers: [], lines: 0 })
  assert.equal(await solving.evaluate(() => Object.keys(pu.pu_q.number).length), Object.keys(GIVENS).length)
  const solved = (lines) => solving.evaluate((lines) => {
    pu.pu_a.line = Object.fromEntries(lines.map((key) => [key, 3]))
    pu.redraw()
    return pu.sol_flag
  }, lines)
  assert.equal(await solved(network.slice(1)), 0, 'a line short is not solved')
  assert.equal(await solved(network), 1, 'the network is, with no number entered')
}))

// The answer checks a page holds: the ids in `pu.answer_check` where the page keeps a Set
// (chinstrap45/penpa-edit#916), else the ticked boxes of its table.
const checksOf = (page) => page.evaluate(() => (pu.answer_check instanceof Set
  ? [...pu.answer_check]
  : [...document.querySelectorAll('#answersetting input:checked')].map((box) => box.id)).sort())
const tick = (page, ids) => page.evaluate((ids) => {
  if (pu.answer_check instanceof Set) {
    pu.answer_check.clear()
    ids.forEach((id) => pu.answer_check.add(id))
  } else {
    document.querySelectorAll('#answersetting input').forEach((box) => { box.checked = ids.includes(box.id) })
  }
}, ids)

for (const [name, url, other] of [['the pinned page', PAGE_URL, ['sol_number', 'sol_surface']], ['the page with boxes', FLOATING_URL, ['sol_number']], ['the page with boxes and none ticked', FLOATING_URL, []], ['a page with no checks ticked', PAGE_URL, []]]) {
  test(`the solve link checks lines only on ${name}, whatever else was ticked, and the board's checks stay`, () => withPage(async (page) => {
    await setUp(page)
    await press(page, 'Find all + candidates')
    await tick(page, other)
    const before = await checksOf(page)
    const { card } = cardOf(page)
    await card.getByRole('button', { name: 'Solve link' }).click()
    const link = await card.getByRole('textbox', { name: 'solve link' }).inputValue()
    assert.deepEqual(await checksOf(page), before, 'the board\'s checks are as they were')
    const solving = await page.context().browser().newPage()
    await solving.goto(`${url}index.html${new URL(link).hash}`)
    await solving.waitForFunction(() => typeof pu !== 'undefined' && pu.point && pu.point.length > 0)
    assert.deepEqual(await checksOf(solving), ['sol_loopline'])
  }, load, url))
}

test('a unique check links too, a board changed since does not, and a marked answer links nothing', () => withPage(async (page) => {
  await setUp(page)
  const { card } = cardOf(page)
  const button = card.getByRole('button', { name: 'Solve link' })
  await press(page, 'Check')
  await button.click()
  assert.match(await card.getByRole('textbox', { name: 'solve link' }).inputValue(), /#m=solve/)
  await page.evaluate(() => { delete pu.pu_q.number[Object.keys(pu.pu_q.number)[0]] })
  await button.click()
  await card.getByText(/the board changed since that answer/).waitFor()
  assert.equal(await card.getByRole('textbox', { name: 'solve link' }).count(), 0)
  await setUp(page)
  await press(page, 'Check')
  assert.equal(await button.isDisabled(), false)
  const { genre } = cardOf(page)
  await genre.selectOption('')
  await genre.selectOption('ubahn-slow-thermo')
  assert.equal(await button.isDisabled(), true, 'a new genre choice forgets the answer')
  await press(page, 'Find all + candidates')
  assert.match(await press(page, 'Find all + candidates'), /no solve link/)
  assert.equal(await button.isDisabled(), true)
}))
