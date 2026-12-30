import { useEffect, useRef } from 'react'
import { Link, Route, Routes } from 'react-router-dom'
import Header from './components/Header.jsx'
import Footer from './components/Footer.jsx'
import { pages } from './lib/pages.js'
import usePageTurn from './lib/usePageTurn.js'
import useForecast from './lib/useForecast.js'

const TITLES = { '/': 'StoneSink', '/forecast': 'Forecast | StoneSink', '/about': 'About | StoneSink' }

export default function App() {
  const shown = usePageTurn(), { pathname, hash, key } = shown, { '/': Home, '/forecast': Forecast, '/about': About } = pages
  const fc = useForecast()          // lives here so a forecast survives a visit to another page
  const main = useRef(null), first = useRef(true), jumped = useRef('')
  useEffect(() => {
    document.title = TITLES[pathname] ?? 'Page not found | StoneSink'
    if (!first.current) main.current.focus({ preventScroll: true })    // keyboard users start at the new page
    first.current = false
  }, [pathname])
  useEffect(() => {
    const target = hash && document.getElementById(hash.slice(1))
    if (!target) return
    // charts load after the jump and push the section down, so aim again until the page settles or the visitor moves
    const jump = jumped.current !== pathname, aim = () => target.scrollIntoView({ behavior: jump ? 'instant' : 'auto' }), o = new ResizeObserver(aim), moves = ['wheel', 'touchstart', 'keydown', 'pointerdown']
    const stop = () => { o.disconnect(); clearTimeout(t); moves.forEach(m => removeEventListener(m, stop)) }, t = setTimeout(stop, 3000)
    aim(); jumped.current = pathname; o.observe(main.current); moves.forEach(m => addEventListener(m, stop, { passive: true }))
    return stop
  }, [pathname, hash, key])
  return <>
    <a className="skip" href="#main">Skip to content</a>
    <Header />
    <main id="main" ref={main} tabIndex={-1}>
      <Routes location={shown}>
        <Route path="/" element={Home && <Home />} />
        <Route path="/forecast" element={Forecast && <Forecast fc={fc} />} />
        <Route path="/about" element={About && <About setup={fc.setup} />} />
        <Route path="*" element={<div className="in block"><h1>Page not found</h1><p><Link to="/">Go to the home page</Link></p></div>} />
      </Routes>
    </main>
    <Footer />
  </>
}
