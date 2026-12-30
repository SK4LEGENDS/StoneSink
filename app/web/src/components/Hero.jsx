import { Component, lazy, Suspense, useState } from 'react'
import { Link } from 'react-router-dom'
import { fmt } from '../lib/format.js'
import hero from '../hero.json'

const HeroScene = lazy(() => import('../scene/HeroScene.jsx'))

/** Without WebGL the green backdrop stays and the page still works. */
class Quiet extends Component {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() { return this.state.failed ? null : this.props.children }
}
const Icon = ({ d }) => <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
const FACTS = [
  ['rock', 'Rock dose', v => `${Math.round(v.app_rate)} t/ha`, 'M3 18l4-9 6-4 7 6 1 7zM7 9l5 4 8-2M12 13l-1 5'],
  ['rain', 'Yearly rain', v => `${Math.round(v.rainfall).toLocaleString('en')} mm`, 'M7 15a4.5 4.5 0 1 1 1-8.9A5.5 5.5 0 0 1 18.500 8 3.600 3.600 0 0 1 18 15M9 18l-1 3M13 18l-1 3M17 18l-1 3'],
  ['temp', 'Temperature', v => `${v.temp.toFixed(1)} °C`, 'M10 14V5a2 2 0 1 1 4 0v9a4 4 0 1 1-4 0zM12 9v8'],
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
        <dl>{FACTS.map(([k, name, f, d]) => <div key={k}><dt><Icon d={d} />{name}</dt><dd>{f(hero.farm)}</dd></div>)}</dl>
        <p className="range"><span>After 3 years of samples, forecast carbon {hero.model.target === 'net' ? 'removal' : 'export'} in years 6 to 10</span><b>{fmt(y.late[0])} to {fmt(y.late[4])} <small>t CO₂/ha</small></b></p>
      </aside>
    </div>
    <p className="drawn">Illustrated field, real forecast</p>
    <button className="pause" onClick={() => setMoving(!moving)}>{moving ? 'Pause motion' : 'Play motion'}</button>
  </section>
}
