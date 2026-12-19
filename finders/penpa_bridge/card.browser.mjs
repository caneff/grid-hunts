// The card in real Penpa+ (#255), run by test_card.py, which serves the fork's
// pinned docs/ (PAGE_URL) and starts the receiver (BRIDGE_URL). The loader is
// run in the page as Tampermonkey would run it, and everything is then done
// through the page: the card's button and Penpa+'s own undo key.

/* global pu */
import assert from 'node:assert/strict'
import fs from 'node:fs'
import test from 'node:test'
import { chromium } from 'playwright'

const { PAGE_URL, BRIDGE_URL, INSTALL } = process.env
const here = (name) => fs.readFileSync(new URL(name, import.meta.url), 'utf8')

// The empty 8x8 setting board, on the served copy of the fork.
const hash = new URL(here('fixtures/empty-8x8.txt').trim()).hash
const loader = here('penpa-bridge.user.js').replace('http://localhost:8765', BRIDGE_URL)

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

test('find all writes light-blue marks, one undo removes them, the next reads them', async () => {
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
    await page.goto(`${PAGE_URL}index.html${hash}`)
    await page.waitForFunction(() => typeof pu !== 'undefined' && pu.point && pu.point.length > 0)
    const welcome = page.getByRole('button', { name: 'Start setting' })
    await welcome.click()
    await page.evaluate((givens) => { Object.assign(pu.pu_q.number, givens); pu.redraw() }, GIVENS)
    await page.addScriptTag({ content: loader })

    const button = page.getByRole('button', { name: 'Find all + candidates' })
    const status = page.locator('#penpa-bridge-card [role=status]')
    const findAll = async () => {
      await button.click()
      await page.locator('#penpa-bridge-card button:not([disabled])').waitFor()
      return status.innerText()
    }
    const written = { numbers: ['0', '0'], lines: 4 }

    assert.match(await findAll(), /^networks: 1 \(every network found\)\nunique!/)
    assert.deepEqual(await marks(page), written)
    await page.keyboard.press('Control+z')
    assert.deepEqual(await marks(page), { numbers: [], lines: 0 }, 'one undo takes back the answer')
    const givens = await page.evaluate(() => Object.keys(pu.pu_q.number).length)
    assert.equal(givens, Object.keys(GIVENS).length, 'and nothing else')

    await findAll()
    const second = await findAll()
    assert.match(second, /based on the light-blue marks/)
    assert.match(second, /using the light-blue marks: 2 cells, 4 lines/)
    assert.deepEqual(await marks(page), written)
    assert.deepEqual(problems, [])
  } finally {
    await browser.close()
  }
})
