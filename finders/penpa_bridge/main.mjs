// The page's entry, which penpa-bridge.user.js adds from the receiver: fresh
// on every page load, so a change here needs a reload, not a userscript
// update. It loads every genre's page module and mounts the card.
import { clear, send, stop, waitForServer } from './card.mjs'
import { genrePicker } from './genre_pick.mjs'
import { openStore } from './settings.mjs'
import { patchTipDrag } from './tipdrag.mjs'
import { mountCard } from './view.mjs'

const base = new URL('..', import.meta.url)

// Penpa+ makes `pu` while the page loads, and again for a new grid.
const getPu = () => window.pu

try {
  const { genres: names } = await (await fetch(new URL('genres', base))).json()
  const genres = Object.fromEntries(await Promise.all(names.map(async (name) =>
    [name, await import(new URL(`genres/${name}.mjs`, base).href)])))
  const store = openStore(window.localStorage)
  const card = mountCard(document, {
    store,
    genres,
    picker: genrePicker(store, genres),
    getPu,
    title: () => document.getElementById('saveinfotitle')?.value ?? '',
    clear: () => clear(getPu()),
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
    card.refresh()
  }, 500)
} catch (error) {
  console.error('penpa bridge: the card did not load', error)
}
