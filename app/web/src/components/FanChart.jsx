import { useState } from 'react'
import useWidth from './useWidth.js'
import { axis, fmt, plural } from '../lib/format.js'

const L = 48, R = 16, T = 40

/** Ten-year range chart. `fixed` keeps one scale for every monitoring length; 'measured' leaves out the very wide zero-year one. */
export default function FanChart({ years, used, mode = 'cumulative', truth, weeks = [], futures = false, fixed = false, label, height = 420 }) {
  const [ref, W] = useWidth()
  const [at, setAt] = useState(null)
  const cum = mode === 'cumulative', D = years[used], B = D[mode]
  const acc = p => { let s = 0; return p.map(v => cum ? s += v : v) }
  const tv = truth && acc(truth), fut = futures && D.paths ? D.paths.slice(0, 40).map(acc) : []
  const all = [0, ...(!fixed ? [D] : fixed === 'measured' && used ? years.slice(1) : years).flatMap(y => [...y[mode][0], ...y[mode][4]]), ...(tv || []), ...fut.flat()]
  const { lo, hi, ticks } = axis(Math.min(...all), Math.max(...all))
  const H = height, strip = weeks.length ? 34 : 0, bottom = H - 44 - strip
  const x0 = q => L + (W - L - R) * q / 40, X = q => x0(cum ? q : q - .5), Y = v => T + (bottom - T) * (1 - (v - lo) / (hi - lo))
  const pts = a => (cum ? [[0, 0]] : []).concat(a.map((v, i) => [i + 1, v])).map(([q, v]) => `${X(q).toFixed(1)},${Y(v).toFixed(1)}`)
  const line = a => 'M' + pts(a).join('L')
  const band = (a, b) => `${line(b)}L${pts(a).reverse().join('L')}Z`
  const stop = x0(4 * D.years), right = stop < W * .6
  const move = e => {
    const f = (e.clientX - e.currentTarget.getBoundingClientRect().left - L) / (W - L - R) * 40
    setAt(f < -1 || f > 41 ? null : Math.max(1, Math.min(40, Math.round(f + (cum ? 0 : .5)))))
  }
  const key = e => {
    const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
    if (d) { e.preventDefault(); setAt(Math.max(1, Math.min(40, (at ?? 0) + d))) } else if (e.key === 'Escape') setAt(null)
  }
  const rows = at && [['Middle', fmt(B[2][at - 1])], ['50% range', `${fmt(B[1][at - 1])} to ${fmt(B[3][at - 1])}`],
    ['90% range', `${fmt(B[0][at - 1])} to ${fmt(B[4][at - 1])}`], ...(tv ? [['True value', fmt(tv[at - 1])]] : [])]
  return <div className="chart" ref={ref} style={{ height: H }}>
    {W > 0 && <svg width={W} height={H} role="img" tabIndex={0} onPointerMove={move} onPointerLeave={() => setAt(null)} onBlur={() => setAt(null)} onKeyDown={key}
      aria-label={`${label} over ten years, using ${plural(D.years)} of measurements. After ten years the middle estimate is ${fmt(D.total[2])} and the 90% range is ${fmt(D.total[0])} to ${fmt(D.total[4])} tonnes of CO2 per hectare. Use the arrow keys to read values.`}>
      <text x={8} y={20}>{label}, t CO₂/ha {cum ? 'since the start' : 'per quarter'}</text>
      {ticks.map(([v, t]) => <g key={t}><line className="rule" x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} /><text x={L - 8} y={Y(v) + 4} textAnchor="end">{t}</text></g>)}
      <path className="b90" d={band(B[0], B[4])} /><path className="b50" d={band(B[1], B[3])} />
      {fut.map((f, i) => <path key={i} className="future" d={line(f)} />)}
      <path className="mid" d={line(B[2])} />{tv && <path className="truth" d={line(tv)} />}
      {D.years > 0 && <><line className="stop" x1={stop} x2={stop} y1={T} y2={bottom} />
        <text x={stop + (right ? 7 : -7)} y={T + 12} textAnchor={right ? 'start' : 'end'}>Measuring stops</text></>}
      {strip > 0 && <g><text x={L - 8} y={bottom + 20} textAnchor="end" aria-hidden="true">Visits</text>
        {weeks.map((w, i) => <circle key={i} className={w <= 52 * D.years ? 'visit on' : 'visit'} cx={x0(w / 13)} cy={bottom + 16} r={3} />)}</g>}
      {Array.from({ length: 11 }, (_, y) => (W >= 480 || y % 2 === 0) && <text key={y} x={x0(4 * y)} y={bottom + strip + 20} textAnchor="middle">{y}</text>)}
      <text x={(L + W - R) / 2} y={H - 6} textAnchor="middle">Years since the rock was spread</text>
      {at && <line className="cross" x1={X(at)} x2={X(at)} y1={T} y2={bottom} />}
    </svg>}
    {at && <div className="tip" style={{ top: T + 22, ...(X(at) > W / 2 ? { right: W - X(at) + 14 } : { left: X(at) + 14 }) }}>
      <b>Year {Math.ceil(at / 4)}, quarter {(at - 1) % 4 + 1}</b>
      {rows.map(([k, v]) => <div key={k}><span>{k}</span><b>{v}</b></div>)}
    </div>}
  </div>
}

export function Legend({ truth, futures, weeks }) {
  return <div className="legend">
    <span><i className="k90" />90% of futures</span><span><i className="k50" />50% of futures</span><span><i className="kmid" />Middle estimate</span>
    {futures && <span><i className="kfut" />Single futures (40 shown)</span>}
    {truth && <span><i className="ktruth" />Simulator’s true value</span>}
    {weeks && <span><i className="kvisit" />Water sample used</span>}
  </div>
}
