import { useEffect, useRef, useState } from 'react'
import useWidth from '../useWidth.js'
import { useMotion } from './Topic.jsx'
import { plural } from '../../lib/format.js'
import { noise } from '../../about.json'

const LAST = noise.steps.length - 1, LO = -3.6, HI = 3.6, ONE = 7

/** The real flow-matching steps of the model for one example farm: noise at step 0, futures at step 10. */
export default function Noise() {
  const [ref, W] = useWidth(), H = W < 640 ? 260 : 340, [at, setAt] = useState(0), [run, setRun] = useState(0), { moving, seen, live } = useMotion(), first = useRef(true), canvas = useRef(null), near = useRef(live)
  near.current = live
  useEffect(() => { if (seen && first.current) { first.current = false; moving ? setRun(1) : setAt(LAST) } }, [seen])
  useEffect(() => {
    if (!run) return
    let id; const start = performance.now()
    const tick = t => { const s = near.current ? Math.min(1, Math.max(0, (t - start - 500) / 3600)) : 1; setAt(Math.round(LAST * s * 10) / 10); if (s < 1) id = requestAnimationFrame(tick) }
    id = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(id)
  }, [run])
  useEffect(() => {
    if (!W) return
    const c = canvas.current, k = Math.min(2, devicePixelRatio), g = c.getContext('2d')
    if (c.width !== Math.round(W * k) || c.height !== Math.round(H * k)) { c.width = Math.round(W * k); c.height = Math.round(H * k) }
    g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, W, H); g.lineJoin = 'round'
    const i = Math.min(LAST - 1, Math.floor(at)), f = at - i, a = noise.steps[i], b = noise.steps[i + 1]
    const line = (n, color, width) => {
      g.strokeStyle = color; g.lineWidth = width; g.beginPath()
      a[n].forEach((v, q) => { const z = Math.min(HI, Math.max(LO, v + (b[n][q] - v) * f)); g.lineTo(4 + (W - 8) * q / 39, H - 34 - (H - 44) * (z - LO) / (HI - LO)) })
      g.stroke()
    }
    a.forEach((_, n) => n !== ONE && line(n, '#8fd3a080', 1.3))
    line(ONE, '#ff8f3d', 2.6)
  }, [at, W, H])
  const step = Math.round(at)
  return <div className="noise"><h3>Watch the model turn noise into futures</h3>
    <div className="screen" ref={ref} style={{ height: H }}>{W > 0 && <svg width={W} height={H} role="img" aria-label={`Step ${step} of ${LAST}: ${step === 0 ? 'random noise' : step === LAST ? 'thirty finished futures' : 'noise turning into futures'}.`}>
      {Array.from({ length: 11 }, (_, y) => <g key={y}><line x1={4 + (W - 8) * y / 10} x2={4 + (W - 8) * y / 10} y1={8} y2={H - 34} />{(W > 480 || y % 2 === 0) && <text x={4 + (W - 8) * y / 10} y={H - 12} textAnchor={y ? y === 10 ? 'end' : 'middle' : 'start'}>{y ? y : 'Year 0'}</text>}</g>)}</svg>}
      <canvas ref={canvas} aria-hidden="true" /></div>
    <div className="row"><label className="slider"><span>Step <b>{step}</b> of {LAST}</span><input type="range" min="0" max={LAST} step="1" value={step} style={{ '--p': `${100 * at / LAST}%` }} aria-valuetext={`Step ${step} of ${LAST}`} onChange={e => { setRun(0); setAt(Number(e.target.value)) }} /></label>
      <button className="btn" onClick={() => setRun(r => r + 1)}>Play again</button></div>
    <p className="note">Real steps from our model for the high-removal example, using {plural(noise.years)} of samples. 30 futures are shown, with one in orange. Each line is the carbon per quarter, on the scale the model works in.</p>
  </div>
}
