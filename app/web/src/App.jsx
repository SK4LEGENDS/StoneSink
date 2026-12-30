import { useEffect, useRef } from 'react'
import { Link, Route, Routes, useLocation } from 'react-router-dom'
import Header from './components/Header.jsx'
import Footer from './components/Footer.jsx'
import Home from './pages/Home.jsx'
import Forecast from './pages/Forecast.jsx'
import About from './pages/About.jsx'
import useForecast from './lib/useForecast.js'

const TITLES = { '/': 'StoneSink', '/forecast': 'Forecast | StoneSink', '/about': 'About | StoneSink' }

export default function App() {
  const { pathname, hash } = useLocation()
  const fc = useForecast()          // lives here so a forecast survives a visit to another page
  const main = useRef(null), first = useRef(true)
  useEffect(() => {
    document.title = TITLES[pathname] ?? 'Page not found | StoneSink'
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
    else window.scrollTo(0, 0)
    if (!first.current) main.current.focus({ preventScroll: true })    // keyboard users start at the new page
    first.current = false
  }, [pathname])
  return <>
    <a className="skip" href="#main">Skip to content</a>
    <Header key={pathname} />
    <main id="main" ref={main} tabIndex={-1}>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/forecast" element={<Forecast fc={fc} />} />
        <Route path="/about" element={<About setup={fc.setup} />} />
        <Route path="*" element={<div className="in block"><h1>Page not found</h1><p><Link to="/">Go to the home page</Link></p></div>} />
      </Routes>
    </main>
    <Footer />
  </>
}
