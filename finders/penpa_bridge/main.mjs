// The page's entry, which penpa-bridge.user.js adds from the receiver: fresh
// on every page load, so a change here needs a reload, not a userscript
// update. It loads the genre's page module and mounts the card.
import { findAll, mountCard } from './card.mjs'

const base = new URL('..', import.meta.url)

// Penpa+ makes `pu` while the page loads; the card needs it only when pressed.
const getPu = () => window.pu

try {
  const { genres: [name] } = await (await fetch(new URL('genres', base))).json()
  const genre = await import(new URL(`genres/${name}.mjs`, base).href)
  mountCard(document, () => findAll({ getPu, genre, name, base: base.href, fetch: window.fetch.bind(window) }))
} catch (error) {
  console.error('penpa bridge: the card did not load', error)
}
