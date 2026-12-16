// Turn blank_board.py's solve link into an edit link written by Penpa+ itself
// (2026-12-16): Penpa+ reads that payload layout only as a solve link, so the
// link is opened as one on upstream Penpa+, switched to the question layer's
// thermometer tool, and re-made with the page's own pu.maketext(). Refuses
// to print a link whose board came through empty.
//
//   uv run blank_board.py | NODE_PATH=~/src/penpa-edit/node_modules node mint_edit_link.mjs > board-link.txt

import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
const require = createRequire(path.join(process.env.NODE_PATH || '.', 'x.js'))
const { chromium } = require('playwright')

const link = fs.readFileSync(0, 'utf8').trim()
const browser = await chromium.launch()
const page = await browser.newPage()
await page.goto(link, { waitUntil: 'networkidle', timeout: 60000 })
await page.waitForFunction(() => typeof pu !== 'undefined' && pu.point && pu.nx, null, { timeout: 60000 })
await page.waitForTimeout(1000)
const made = await page.evaluate(() => {
  pu.mode_qa('pu_q')
  pu.mode_set('special')
  pu.submode_check('sub_specialthermo')
  return { cells: pu.centerlist.length, icons: Object.keys(pu.pu_q.symbol).length, link: pu.maketext() }
})
if (made.cells === 0 || made.icons === 0) {
  console.error(`mint_edit_link: the board came through empty (${made.cells} cells, ${made.icons} icons)`)
  process.exit(1)
}
console.error(`mint_edit_link: ${made.cells} cells, ${made.icons} icons`)
console.log(made.link)
await browser.close()
