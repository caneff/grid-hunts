// What the card remembers, in one `localStorage` entry: its settings, where
// it sits, and the genre chosen for each puzzle title.

const KEY = 'penpa-bridge'
const DEFAULTS = {
  cap: 50, // networks up to
  seconds: 20, // per solver run
  clearFirst: false,
  tipDrag: true,
  tab: 'solve',
  folded: false,
  docked: false,
  place: null, // {left, top} once dragged
  genres: {} // puzzle title -> genre name, '' for none
}

export function openStore (storage) {
  let data = { ...DEFAULTS }
  try {
    Object.assign(data, JSON.parse(storage.getItem(KEY)))
  } catch (error) {
    console.warn('penpa bridge: the saved settings did not parse, using the defaults', error)
    data = { ...DEFAULTS }
  }
  return {
    get: (key) => data[key],
    set (key, value) {
      data[key] = value
      storage.setItem(KEY, JSON.stringify(data))
    }
  }
}
