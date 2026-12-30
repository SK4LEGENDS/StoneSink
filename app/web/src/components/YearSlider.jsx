import { plural } from '../lib/format.js'

export default function YearSlider({ years, used, onChange }) {
  const max = years.length - 1
  return <label className="slider">
    <span>Years measured <b>{years[used].years}</b></span>
    <input type="range" style={{ "--p": `${100 * used / (years.length - 1)}%` }} min={0} max={max || 1} disabled={!max} value={used} aria-valuetext={plural(years[used].years)} onChange={e => onChange(Number(e.target.value))} />
    <span className="ticks" aria-hidden="true">{years.map(y => <i key={y.years}>{y.years}</i>)}</span>
  </label>
}
