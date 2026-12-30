import { lazy, Suspense, useState } from 'react'
import { Link } from 'react-router-dom'
import { fmt } from '../lib/format.js'
import { Icon, ICONS } from '../lib/icons.jsx'
import Quiet from './Quiet.jsx'
import hero from '../hero.json'

const HeroScene = lazy(() => import('../scene/HeroScene.jsx'))

const FACTS = [
  ['app_rate', 'Rock dose', v => `${Math.round(v.app_rate)} t/ha`],
  ['rainfall', 'Yearly rain', v => `${Math.round(v.rainfall).toLocaleString('en')} mm`],
  ['temp', 'Temperature', v => `${v.temp.toFixed(1)} °C`],
]

export default function Hero() {
  const [moving, setMoving] = useState(() => !matchMedia('(prefers-reduced-motion:reduce)').matches), [ready, setReady] = useState(false)
  const y = hero.years[3]
  return <section className={'field dark' + (ready ? ' ready' : '')}>
    <Quiet><Suspense fallback={null}><HeroScene moving={moving} onReady={() => setReady(true)} /></Suspense></Quiet>
    <div className="in">
      <div className="say">
        <h1>Forecast <em>ten years</em> of carbon removal from a few years of samples</h1>
        <p>Crushed rock spread on farmland slowly removes CO₂. StoneSink reads early water samples and draws 200 possible futures.</p>
        <Link className="btn go big" to="/forecast">Try the forecast
          <svg viewBox="0 0 30 12" width="30" height="12" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2 1l5 5-5 5" /><path d="M12 1l5 5-5 5" /><path d="M22 1l5 5-5 5" /></svg></Link>
      </div>
      <aside className="glass" aria-label="Example farm">
        <p className="who">Example farm <span>simulated</span></p>
        <dl>{FACTS.map(([k, name, f]) => <div key={k}><dt><Icon d={ICONS[k]} />{name}</dt><dd>{f(hero.farm)}</dd></div>)}</dl>
        <p className="range"><span>After 3 years of samples, forecast carbon {hero.model.target === 'net' ? 'removal' : 'export'} in years 6 to 10</span><b>{fmt(y.late[0])} to {fmt(y.late[4])} <small>t CO₂/ha</small></b></p>
      </aside>
    </div>
    <p className="drawn">Illustrated field, real forecast</p>
    <button className="pause" onClick={() => setMoving(!moving)}>{moving ? 'Pause motion' : 'Play motion'}</button>
  </section>
}
