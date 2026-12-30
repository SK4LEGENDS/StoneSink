import { useEffect, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { SITE } from '../site.js'

const Go = () => <Link className="cta" to="/forecast">Try the forecast
  <i><svg viewBox="0 0 12 12" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2.500 9.500l7-7M4 2.500h5.500V8" /></svg></i></Link>

export default function Header() {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation(), go = pathname !== '/forecast'
  useEffect(() => setOpen(false), [pathname])
  return <header className="top" onKeyDown={e => e.key === 'Escape' && setOpen(false)}>
    <div className="bar">
      <Link className="logo" to="/">
        <svg viewBox="0 0 16 16" width="26" height="26" aria-hidden="true"><path d="M2 13 5 4l5-2 4 6-2 5z" /></svg>StoneSink
      </Link>
      <button className="menu" aria-expanded={open} aria-controls="nav" onClick={() => setOpen(!open)}>{open ? 'Close' : 'Menu'}</button>
      <nav id="nav" className={open ? 'open' : ''} aria-label="Main">
        <NavLink to="/" end>Home</NavLink>
        <NavLink to="/forecast">Forecast</NavLink>
        <NavLink to="/about">About</NavLink>
        {go && <Go />}
      </nav>
      <div className="acts">
        <a className="round" href={SITE.github} aria-label="Code on GitHub" title="Code on GitHub"><svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M8 7l-5 5 5 5M16 7l5 5-5 5M13.500 4.500l-3 15" /></svg></a>
        {go && <Go />}
      </div>
    </div>
  </header>
}
