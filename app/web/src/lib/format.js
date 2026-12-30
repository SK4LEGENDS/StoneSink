export const fmt = x => { x = Math.abs(x) < .005 ? 0 : x; return x.toFixed(Math.abs(x) >= 100 ? 0 : Math.abs(x) >= 10 ? 1 : 2) }
export const plural = y => `${y} year${y === 1 ? '' : 's'}`
export const sum = (a, from = 0) => a.slice(from).reduce((x, y) => x + y, 0)
export const filled = v => String(v ?? '').trim() !== ''

/** Round axis: step and end values that cover lo..hi in about five steps. */
export function axis(lo, hi) {
  if (hi - lo < 1e-6) hi = lo + 1
  if (-lo < .02 * hi) lo = 0                      // a hair below zero needs no axis of its own
  const raw = (hi - lo) / 5, m = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 5, 10].map(k => k * m).find(k => k >= raw * .999)
  const a = Math.floor(lo / step + 1e-9), b = Math.ceil(hi / step - 1e-9)
  const dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9))
  return { lo: a * step, hi: b * step, ticks: Array.from({ length: b - a + 1 }, (_, i) => [(a + i) * step, a + i ? ((a + i) * step).toFixed(dec) : '0']) }
}
