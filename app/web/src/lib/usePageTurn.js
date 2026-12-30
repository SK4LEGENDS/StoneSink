import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useLocation, useNavigationType } from 'react-router-dom'
import { loadPage } from './pages.js'

let turning = Promise.resolve()
/** Resolves once no page change is running. Heavy 3D scenes wait for it, so they cannot make the change stutter. */
export const settled = () => turning

const places = new Map()           // how far down each visited page was, for the back button
const root = document.documentElement
const still = () => matchMedia('(prefers-reduced-motion:reduce)').matches

/** The location to draw. It follows the address once the next page is loaded, with an animated change between pages. */
export default function usePageTurn() {
  const now = useLocation(), back = useNavigationType() === 'POP', [shown, setShown] = useState(now), latest = useRef(now)
  latest.current = now
  useEffect(() => {
    // the browser's own scroll memory would move the old page before the new one is drawn; a reload may still use it
    history.scrollRestoration = 'manual'
    const auto = () => { history.scrollRestoration = 'auto' }
    addEventListener('pagehide', auto)
    return () => removeEventListener('pagehide', auto)
  }, [])
  useEffect(() => {
    if (now === shown) return
    if (now.pathname === shown.pathname) {
      if (!now.hash && !back) scrollTo({ top: 0 })
      return setShown(now)
    }
    let off = false
    const draw = () => {
      flushSync(() => setShown(latest.current))
      if (!latest.current.hash) scrollTo({ top: back && places.get(latest.current.key) || 0, behavior: 'instant' })
    }
    loadPage(now.pathname).then(() => {
      if (off) return
      places.set(shown.key, scrollY)
      if (!document.startViewTransition || still()) return draw()
      // both pages open on a green panel: when it is on screen it changes shape instead of fading
      root.classList.toggle('panel', scrollY < 240 && !now.hash && !(back && places.get(now.key) > 240))
      const t = document.startViewTransition(draw)
      t.ready.catch(() => {})      // skipped when the visitor clicks again or the tab is hidden
      turning = t.finished.catch(() => {}).then(() => { if (latest.current === now) root.classList.remove('panel') })
    }, () => location.reload())    // the page's file is gone after a rebuild, so start afresh at the new address
    return () => { off = true }
  }, [now, shown])
  return shown
}
