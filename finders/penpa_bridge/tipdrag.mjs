// Thermometer editing as on SudokuMaker: a press on the tip of a thermometer
// picks that thermometer up again instead of starting a new one, so dragging
// back shortens it (Penpa+'s own re_special pops the last cell) and dragging
// on lengthens it.

// Penpa+'s drag works on the last thermometer in the list, so the picked one
// swaps places with it; both places are recorded first, so one undo puts them
// back.
function reopenTip (pu, num, arr) {
  if (arr !== 'thermo' && arr !== 'nobulbthermo') return false
  const list = pu[pu.mode.qa][arr]
  for (let i = list.length - 1; i >= 0; i--) {
    const thermo = list[i]
    if (!thermo || thermo.length < 2 || thermo.at(-1) !== num) continue
    const j = list.length - 1
    pu.record(arr, i)
    if (i !== j) {
      pu.record(arr, j)
      ;[list[i], list[j]] = [list[j], list[i]]
      const colours = pu[`${pu.mode.qa}_col`][arr]
      if (colours) [colours[i], colours[j]] = [colours[j], colours[i]]
    }
    pu.drawing = true
    pu.last = num
    return true
  }
  return false
}

// A fork with its own tip pick-up (chinstrap45/penpa-edit#847) has this method;
// there the bridge stays out of the way and its setting does nothing.
export const hasNativeTipDrag = (pu) => typeof pu?.re_specialpickup === 'function'

// Patch the live `pu` once; `on()` is the setting. Call again after a new grid
// or a loaded link replaces it.
export function patchTipDrag (pu, on) {
  if (!pu || pu.tipDragPatched || hasNativeTipDrag(pu)) return
  const down = pu.re_specialdown
  pu.re_specialdown = function (num, arr) {
    if (!on() || !reopenTip(this, num, arr)) down.call(this, num, arr)
  }
  pu.tipDragPatched = true
}
