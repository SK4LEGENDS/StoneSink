import { useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'

export default function Header() {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  return <header className="top" onKeyDown={e => e.key === 'Escape' && setOpen(false)}>
    <div className="in">
      <Link className="logo" to="/">
        <svg viewBox="0 0 16 16" width="24" height="24" aria-hidden="true"><path d="M2 13 5 4l5-2 4 6-2 5z" /></svg>StoneSink
      </Link>
      <button className="menu" aria-expanded={open} aria-controls="nav" onClick={() => setOpen(!open)}>{open ? 'Close' : 'Menu'}</button>
      <nav id="nav" className={open ? 'open' : ''} aria-label="Main">
        <NavLink to="/" end>Home</NavLink>
        <NavLink to="/forecast">Forecast</NavLink>
        <NavLink to="/about">About</NavLink>
        {pathname !== '/forecast' && <Link className="btn go" to="/forecast">Try the forecast</Link>}
      </nav>
    </div>
  </header>
}
