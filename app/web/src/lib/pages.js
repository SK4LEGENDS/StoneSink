// Each page is its own file. The first one loads before anything is drawn, the others while the browser is idle.
const LOAD = { '/': () => import('../pages/Home.jsx'), '/forecast': () => import('../pages/Forecast.jsx'), '/about': () => import('../pages/About.jsx') }
const tidy = path => path.replace(/(.)\/+$/, '$1')

export const pages = {}
export async function loadPage(path) {
  const p = tidy(path)
  if (LOAD[p]) pages[p] ??= (await LOAD[p]()).default
}
export const loadRest = () => (window.requestIdleCallback ?? (f => setTimeout(f, 1500)))(() => Object.keys(LOAD).forEach(p => loadPage(p).catch(() => {})))
