// Which genre the card solves: the one chosen for this puzzle, else the one
// whose page module knows the title, else none (''), so no puzzle is solved
// under rules nobody named. A choice is kept by title; an untitled puzzle's
// lasts while its `pu` is the page's.

export function genrePicker (store, genres) {
  let untitled = {}
  return {
    pick (title, pu) {
      const kept = store.get('genres')
      let chosen
      if (title) chosen = Object.hasOwn(kept, title) ? kept[title] : undefined
      else if (untitled.pu === pu) chosen = untitled.name
      if (chosen === '' || Object.hasOwn(genres, chosen ?? '')) return chosen
      return Object.keys(genres).find((name) => genres[name].matchesTitle(title)) ?? ''
    },
    choose (name, title, pu) {
      if (title) store.set('genres', { ...store.get('genres'), [title]: name })
      else untitled = { pu, name }
    }
  }
}
