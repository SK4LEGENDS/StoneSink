import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { fmt, plural } from '../lib/format.js'
import Quiet from './Quiet.jsx'
import hero from '../hero.json'

const StoryScene = lazy(() => import('../scene/StoryScene.jsx'))

export default function Story() {
  const box = useRef(null), [scene, setScene] = useState(0), [years, setYears] = useState(1), [near, setNear] = useState(false), [visible, setVisible] = useState(false), [plain, setPlain] = useState(false)
  const [still] = useState(() => matchMedia('(prefers-reduced-motion:reduce)').matches)
  const net = hero.model.target === 'net', [lo, , , , hi] = hero.years[still ? 3 : years].late
  const steps = [
    ['Crushed rock goes on the field', <p>Basalt is ground up and spread over the soil. Small grains have more surface, so they react faster than whole rock.</p>],
    ['Rain brings CO₂ into the soil', <p>Water takes up CO₂ from the air and the soil. That makes a very weak acid, which soaks down between the grains.</p>],
    ['The rock locks the carbon up', <p>The acid slowly dissolves the basalt. The CO₂ turns into bicarbonate, which stays dissolved in the water. <span className="key">Orange marks the carbon.</span></p>],
    ['Water carries it out of the field', <p>The carbon leaves with the drainage. Sampling that water shows how much was captured, but every visit and lab test costs money.</p>],
    ['StoneSink draws 200 possible futures', <><p>{still ? 'The longer the field is measured, the closer the futures get.' : 'Keep scrolling to measure for longer and watch the futures change.'} After <b>{plural(still ? 3 : years)}</b> of samples, the likely {net ? 'removal' : 'carbon export'} in years 6 to 10 is</p><p className="big-range">{fmt(lo)} to {fmt(hi)} <small>t CO₂/ha</small></p></>],
  ]
  const progress = useCallback(() => {
    const r = box.current.getBoundingClientRect()
    return Math.min(4.999, Math.max(0, -r.top / Math.max(1, r.height - innerHeight) * 5))
  }, [])
  useEffect(() => {
    const on = () => setScene(Math.floor(progress()))
    const a = new IntersectionObserver(([e]) => { if (e.isIntersecting) setNear(true) }, { rootMargin: '120% 0px' }), b = new IntersectionObserver(([e]) => setVisible(e.isIntersecting))
    a.observe(box.current); b.observe(box.current); on(); addEventListener('scroll', on, { passive: true })
    return () => { a.disconnect(); b.disconnect(); removeEventListener('scroll', on) }
  }, [progress])
  const jump = i => { const r = box.current.getBoundingClientRect(); scrollTo(0, scrollY + r.top + (i + (i === 4 ? .45 : .4)) / 5 * (r.height - innerHeight)) }
  return <section className={'story' + (plain ? ' plain' : '')} ref={box} aria-label="How it works">
    <div className="panel">
      {near && !plain && <Quiet onFail={() => setPlain(true)}><Suspense fallback={null}><StoryScene {...{ progress, still, visible }} onYears={setYears} /></Suspense></Quiet>}
      <div className="tale">
        {steps.map(([h, body], i) => <div key={h} className={i === scene ? 'on' : ''}><h2>{h}</h2>{body}</div>)}
        <div className="pips">{steps.map(([h], i) => <button key={h} aria-label={h} aria-current={i === scene ? 'step' : undefined} onClick={() => jump(i)} />)}</div>
      </div>
      <p className="drawn">{scene === 4 ? 'Real model output for one simulated farm' : 'Illustration, not to scale'}</p>
    </div>
  </section>
}
