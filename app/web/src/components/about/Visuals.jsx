import { useEffect, useState } from 'react'
import { useMotion } from './Topic.jsx'
import { fmt } from '../../lib/format.js'
import hero from '../../hero.json'

const VISITS = 130, SHORT = 39          // one visit every four weeks for ten years, and for three
export function Visits() {
  return <figure className="visits"><div className="cells" aria-hidden="true">{Array.from({ length: VISITS }, (_, i) => <i key={i} className={i < SHORT ? 'on' : ''} />)}</div>
    <figcaption><b>{VISITS} visits</b> to measure a field every four weeks for ten years. Stopping after three years would take <b className="hot">{SHORT}</b>, if a forecast can be trusted for the rest.</figcaption></figure>
}

/** Real ranges for one example farm, one monitoring length after the other. */
export function HowLong() {
  const { moving, live } = useMotion(), [y, setY] = useState(moving ? 0 : 3)
  useEffect(() => { if (!moving || !live) return; const t = setInterval(() => setY(v => (v + 1) % 6), 1500); return () => clearInterval(t) }, [moving, live])
  const late = hero.years.map(d => d.late), max = Math.max(...late.map(l => l[4])) * 1.04, truth = hero.truth?.slice(20).reduce((a, b) => a + b, 0)
  return <div className="long" role="img" aria-label={`For one example farm, the forecast range for years 6 to 10 shrinks from ${fmt(late[0][0])} to ${fmt(late[0][4])} tonnes with no measuring to ${fmt(late[5][0])} to ${fmt(late[5][4])} after five years.`}>
    <div className="yrs">{Array.from({ length: 10 }, (_, i) => <i key={i} className={i < y ? 'on' : ''}>{i + 1}</i>)}</div>
    <p><b>{y ? `${y} year${y > 1 ? 's' : ''} measured` : 'Nothing measured'}</b></p>
    <div className="span"><i style={{ left: `${100 * late[y][0] / max}%`, right: `${100 - 100 * late[y][4] / max}%` }} />{truth && <u style={{ left: `${100 * truth / max}%` }} />}</div>
    <p className="ends"><span>{fmt(late[y][0])} to {fmt(late[y][4])} t CO₂/ha</span>{truth && <span><u />True value</span>}</p>
  </div>
}

/** Which planned visits gave a sample, for the example farm shown on the landing page. */
export function Record() {
  const got = new Set(hero.weeks.map(w => Math.floor((w - 1) / 4))), n = 65
  return <figure className="record"><div className="years5" role="img" aria-label={`${got.size} of ${n} planned visits in five years gave a water sample.`}>{Array.from({ length: 5 }, (_, y) => <div key={y} style={{ '--y': y }}><span>Year {y + 1}</span>{Array.from({ length: 13 }, (_, i) => <i key={i} className={got.has(y * 13 + i) ? 'on' : ''} />)}</div>)}</div>
    <figcaption>One example farm: {got.size} of {n} planned visits gave a sample. The rest were missed, or no water was draining that week.</figcaption></figure>
}

export function Twin() {
  const col = rock => <div className={'col' + (rock ? ' rock' : '')} aria-hidden="true"><i className="crop" /><i className="topsoil" /><i className="deep" />{[0, 1, 2, 3, 4, 5].map(k => <u key={k} style={{ '--k': k }} />)}</div>
  return <div className="twin" role="group" aria-label="Net removal is the farm with rock minus the same farm without rock">
    <div>{col(true)}<b>With rock</b></div><span>−</span><div>{col(false)}<b>Without rock</b></div><span>=</span><div className="net"><strong>Net removal</strong><p>The carbon the rock itself removed</p></div></div>
}
