// A stand-in for Penpa+'s `pu` with the parts the page modules touch: the
// layers, `record()` as class_p.js keeps it (one entry per write, with the
// value before it and the undo group), and an undo of the last group. An
// 8x8 board's size unless told otherwise.
export function fakePu ({ nx = 12, ny = 12, number = {}, line = {}, thermo = [], answerThermo = [] } = {}) {
  const pu = {
    nx,
    ny,
    nx0: nx + 4,
    mode: { qa: 'pu_a' },
    undoredo_counter: 0,
    history: [],
    pu_q: { number: { ...number }, line: { ...line }, thermo },
    pu_a: { number: {}, line: {}, thermo: answerThermo },
    redraws: 0,
    redraw () { this.redraws++ },
    record (arr, key, group) {
      const layer = this.mode.qa
      this.history.push({ layer, arr, key, before: this[layer][arr][key], group })
    },
    undoGroup () {
      const group = this.history.at(-1)?.group
      while (group !== undefined && this.history.at(-1)?.group === group) {
        const { layer, arr, key, before } = this.history.pop()
        if (before === undefined) delete this[layer][arr][key]
        else this[layer][arr][key] = before
      }
    }
  }
  return pu
}
