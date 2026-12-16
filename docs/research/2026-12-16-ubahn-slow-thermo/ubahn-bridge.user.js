// ==UserScript==
// @name         U-Bahn thermo bridge
// @namespace    grid-hunts
// @version      4
// @description  Load the U-Bahn slow-thermometer bridge from the local solver on every Penpa+ page load
// @match        https://chinstrap45.github.io/penpa-edit/*
// @match        https://swaroopg92.github.io/penpa-edit/*
// @grant        GM_xmlhttpRequest
// @grant        unsafeWindow
// @connect      localhost
// @updateURL    https://raw.githubusercontent.com/caneff/grid-hunts/main/docs/research/2026-12-16-ubahn-slow-thermo/ubahn-bridge.user.js
// @downloadURL  https://raw.githubusercontent.com/caneff/grid-hunts/main/docs/research/2026-12-16-ubahn-slow-thermo/ubahn-bridge.user.js
// ==/UserScript==

// A loader (2026-12-16): the bridge's code is `ubahn-bridge.js`, which
// bridge_server.py serves from disk. Each page load fetches it and runs it
// with this script's two grants passed in, so a change to it needs a page
// reload, not a Tampermonkey update. With no server running, a small note
// says so and nothing else happens.
(function () {
  'use strict'
  const SOURCE = 'http://localhost:8765/ubahn-bridge.js'
  function note (text) {
    const div = document.createElement('div')
    div.textContent = text
    div.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:99999;background:#fff;border:1px solid #888;' +
      'padding:4px 8px;font:12px sans-serif;color:#666'
    document.body.append(div)
  }
  GM_xmlhttpRequest({
    method: 'GET',
    url: SOURCE,
    onload: (res) => {
      if (res.status !== 200) { note(`U-Bahn bridge: ${SOURCE} answered ${res.status}`); return }
      // eslint-disable-next-line no-new-func
      new Function('unsafeWindow', 'GM_xmlhttpRequest', res.responseText)(unsafeWindow, GM_xmlhttpRequest)
    },
    onerror: () => note('U-Bahn bridge: solver not running (uv run bridge_server.py)')
  })
})()
