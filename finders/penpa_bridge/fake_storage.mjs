// A stand-in for `localStorage`: text in, text out.
export function fakeStorage (items = {}) {
  const held = new Map(Object.entries(items))
  return {
    getItem: (key) => held.get(key) ?? null,
    setItem: (key, value) => held.set(key, String(value))
  }
}
