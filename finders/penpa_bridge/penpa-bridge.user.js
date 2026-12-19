// ==UserScript==
// @name         Penpa+ solver bridge
// @namespace    grid-hunts
// @version      1
// @description  Put the local solver's card on the Penpa+ setting page
// @match        https://chinstrap45.github.io/penpa-edit/*
// @match        https://swaroopg92.github.io/penpa-edit/*
// @grant        none
// @updateURL    https://raw.githubusercontent.com/caneff/grid-hunts/main/finders/penpa_bridge/penpa-bridge.user.js
// @downloadURL  https://raw.githubusercontent.com/caneff/grid-hunts/main/finders/penpa_bridge/penpa-bridge.user.js
// ==/UserScript==

// A loader: the card's code is the modules bridge_server.py serves from disk.
// With no server running, a small note says so and nothing else happens.
(function () {
  'use strict'
  const SOURCE = 'http://localhost:8765/modules/main.mjs'
  const script = document.createElement('script')
  script.type = 'module'
  script.src = SOURCE
  script.onerror = () => {
    const note = document.createElement('div')
    note.textContent = 'Penpa+ bridge: solver not running (uv run finders/penpa_bridge/bridge_server.py)'
    note.style.cssText = 'position:fixed;right:8px;bottom:8px;z-index:99999;background:#fff;border:1px solid #888;' +
      'padding:4px 8px;font:12px sans-serif;color:#666'
    document.body.append(note)
  }
  document.head.append(script)
})()
