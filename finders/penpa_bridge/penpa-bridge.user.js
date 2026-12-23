// ==UserScript==
// @name         Penpa+ solver bridge
// @namespace    grid-hunts
// @version      6
// @description  Put the local solver's card on the Penpa+ setting page
// @match        https://chinstrap45.github.io/penpa-edit/*
// @match        https://swaroopg92.github.io/penpa-edit/*
// @grant        none
// @updateURL    https://raw.githubusercontent.com/caneff/grid-hunts/main/finders/penpa_bridge/penpa-bridge.user.js
// @downloadURL  https://raw.githubusercontent.com/caneff/grid-hunts/main/finders/penpa_bridge/penpa-bridge.user.js
// ==/UserScript==

// A loader: the card's code is the modules bridge_server.py serves from disk.
// With no receiver there is no card to load, so a small one here offers Start
// server (view.mjs's link) and loads the real one once the receiver answers.
(function () {
  'use strict'
  const BASE = 'http://localhost:8765/'
  let offer
  let closed = false

  const up = () => fetch(BASE + 'ping').then((response) => response.ok, () => false)

  const load = () => {
    const script = document.createElement('script')
    script.type = 'module'
    script.src = BASE + 'modules/main.mjs'
    // Gone between the ping and the load: wait for it again.
    script.onerror = async () => {
      if (await up()) console.error('penpa bridge: ' + script.src + ' did not load')
      else wait()
    }
    document.head.append(script)
  }

  const show = () => {
    if (offer || closed) return
    offer = document.createElement('div')
    offer.id = 'penpa-bridge-down'
    offer.style.cssText = 'position:fixed;top:160px;right:24px;z-index:900;width:320px;box-sizing:border-box;padding:10px;' +
      'text-align:left;background:var(--ui-card-fill,#fbfaf7);color:var(--ui-ink,#23262c);' +
      'border:1px solid var(--ui-card-edge,#cfc9bb);border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.3);' +
      'font:13px/1.35 var(--ui-font,system-ui,sans-serif)'
    const text = document.createElement('div')
    text.textContent = 'The solver is not running.'
    const dot = document.createElement('span')
    dot.style.cssText = 'display:inline-block;width:8px;height:8px;margin-right:6px;border-radius:50%;' +
      'background:var(--ui-bad,#c0392b)'
    text.prepend(dot)
    const start = document.createElement('a')
    start.href = 'penpa-bridge://start'
    start.textContent = 'Start server'
    start.style.cssText = 'display:inline-block;margin-top:8px;padding:8px 12px;text-decoration:none;' +
      'border-radius:4px;background:var(--ui-accent,#3b6fb6);color:#fff'
    const close = document.createElement('button')
    close.type = 'button'
    close.textContent = '\u00d7'
    close.setAttribute('aria-label', 'Close')
    close.style.cssText = 'position:absolute;top:4px;right:6px;border:0;background:none;cursor:pointer;' +
      'font-size:18px;line-height:1;color:inherit'
    close.onclick = () => {
      closed = true
      offer.remove()
      offer = undefined
    }
    offer.append(close, text, start)
    document.body.append(offer)
  }

  const wait = async () => {
    if (await up()) {
      offer?.remove()
      offer = undefined
      load()
    } else {
      show()
      setTimeout(wait, 1000)
    }
  }

  wait()
})()
