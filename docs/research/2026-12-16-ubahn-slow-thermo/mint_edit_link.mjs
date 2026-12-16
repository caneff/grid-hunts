// Turn blank_board.py's link into an edit link written by Penpa+ itself
// (2026-12-16): the chinstrap45 fork's edit page refuses an edit link in the
// solve-link payload layout, so the link is opened on upstream Penpa+, which
// takes it, and re-made with the page's own pu.maketext().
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
console.log(await page.evaluate(() => pu.maketext()))
await browser.close()
