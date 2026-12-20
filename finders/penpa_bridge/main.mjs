// The page's entry, which penpa-bridge.user.js adds from the receiver: fresh
// on every page load, so a change here needs a reload, not a userscript
// update. It loads every genre's page module and mounts the card.
import { clear, linkFor, send, stop, waitForServer } from './card.mjs'
import { genrePicker } from './genre_pick.mjs'
import { guardLinks } from './marks.mjs'
import { openStore } from './settings.mjs'
import { patchTipDrag } from './tipdrag.mjs'
import { mountCard } from './view.mjs'

const base = new URL('..', import.meta.url)

// Penpa+ makes `pu` while the page loads, and again for a new grid.
const getPu = () => window.pu

// The desk's `addCard` (penpa-edit docs/ui/desk.js), or undefined on a page
// without it. desk.js may come after this module, so wait for the page's load,
// which its scripts hold back.
async function deskAddCard () {
  if (document.readyState !== 'complete') {
    await new Promise((resolve) => window.addEventListener('load', resolve, { once: true }))
  }
  // A desk that failed to build leaves the card floating.
  const desk = await window.deskReady?.catch((error) => {
    console.warn('penpa bridge: the desk did not build, so the card floats', error)
  })
  return desk?.addCard
}

try {
  const { genres: names } = await (await fetch(new URL('genres', base))).json()
  const genres = Object.fromEntries(await Promise.all(names.map(async (name) =>
    [name, await import(new URL(`genres/${name}.mjs`, base).href)])))
  const store = openStore(window.localStorage)
  // Marks can be on a board before any run: guard its links at once.
  guardLinks(getPu())
  const card = mountCard(document, {
    addCard: await deskAddCard(),
    store,
    genres,
    picker: genrePicker(store, genres),
    getPu,
    title: () => document.getElementById('saveinfotitle')?.value ?? '',
    clear: () => clear(getPu()),
    linkFor: (solved) => linkFor({
      getPu,
      genre: genres[card.picked()],
      solved,
      boxes: [...document.querySelectorAll('#answersetting .solcheck, #answersetting .solcheck_or')]
    }),
    stop: () => stop({ base: base.href, fetch: window.fetch.bind(window) }),
    reachable: () => waitForServer({
      base: base.href,
      fetch: window.fetch.bind(window),
      pause: () => new Promise((resolve) => setTimeout(resolve, 1000))
    }),
    send: (name, action) => send({
      action,
      getPu,
      genre: genres[name],
      name,
      base: base.href,
      fetch: window.fetch.bind(window),
      limits: { cap: store.get('cap'), seconds: store.get('seconds') },
      clearFirst: store.get('clearFirst')
    })
  })
  // The title, and `pu` itself, change with no event to hear.
  setInterval(() => {
    patchTipDrag(getPu(), () => store.get('tipDrag'))
    guardLinks(getPu())
    card.refresh()
  }, 500)
} catch (error) {
  console.error('penpa bridge: the card did not load', error)
}
