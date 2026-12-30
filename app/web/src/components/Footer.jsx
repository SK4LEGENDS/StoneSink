import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { SITE } from '../site.js'
import back from '../assets/hills-back.webp'
import front from '../assets/hills-front.webp'

const GROUPS = [
  ['Pages', [['Home', '/'], ['Forecast', '/forecast'], ['About', '/about']]],
  ['The project', [['The problem', '/about#problem'], ['Our question', '/about#question'], ['The data', '/about#data'], ['The model', '/about#model']]],
  ['Findings', [['Results', '/about#results'], ['Limits', '/about#limits'], ['Team and sources', '/about#sources']]],
]

export default function Footer() {
  const who = [SITE.team.join(', '), SITE.course, SITE.college].filter(Boolean)
  const land = useRef(null), [up, setUp] = useState(false)
  useEffect(() => {
    const o = new IntersectionObserver(([e]) => setUp(e.isIntersecting), { threshold: .35 })
    o.observe(land.current)
    return () => o.disconnect()
  }, [])
  return <footer>
    <div className="in">
      <div className="who">
        <Link className="logo" to="/"><svg viewBox="0 0 16 16" width="28" height="28" aria-hidden="true"><path d="M2 13 5 4l5-2 4 6-2 5z" /></svg>StoneSink</Link>
        <p>Ten-year carbon removal forecasts from a few years of measurements.</p>
        {who.map(t => <p key={t}>{t}</p>)}
        <a className="code" href={SITE.github}>Code on GitHub</a>
        <p className="limit">Trained on simulated farms only. Not advice for real fields.</p>
      </div>
      {GROUPS.map(([name, links]) => <nav key={name} aria-label={name}><h2>{name}</h2>{links.map(([t, to]) => <Link key={to} to={to}>{t}</Link>)}</nav>)}
    </div>
    <div className={'land' + (up ? ' up' : '')} ref={land} aria-hidden="true">
      <img src={back} alt="" width="2600" height="1000" loading="lazy" />
      <span>stonesink</span>
      <img src={front} alt="" width="2600" height="1000" loading="lazy" />
    </div>
  </footer>
}
