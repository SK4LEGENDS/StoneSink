import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import DataTable from '../components/DataTable.jsx'
import FanChart, { Legend } from '../components/FanChart.jsx'
import FarmStage from '../components/FarmStage.jsx'
import Futures3D from '../components/Futures3D.jsx'
import YearSlider from '../components/YearSlider.jsx'
import { readRows, save } from '../lib/csv.js'
import { fmt, plural, sum } from '../lib/format.js'
import { Icon, ICONS } from '../lib/icons.jsx'
import { yearsIn } from '../lib/useForecast.js'
import low from '../assets/farm-low.webp'
import middle from '../assets/farm-middle.webp'
import high from '../assets/farm-high.webp'

const PICTURE = { low, middle, high }
const FACT = { app_rate: ['Rock dose', 't/ha'], grain_size: ['Grain size', 'µm'], rainfall: ['Yearly rain', 'mm'], temp: ['Temperature', '°C'], lime: ['Lime', 't/ha'], soil_ph: ['Soil pH', ''] }
const WX = { rain_mm: 'Rain (mm)', temp_c: 'Temperature (°C)', drainage_mm: 'Drainage (mm)' }
const GROUPS = ['Treated field', 'Untreated plot']

export default function Forecast({ fc }) {
  const result = useRef(null), row = useRef(null)
  // on phones the farms sit in a sideways row: keep the chosen one in view
  useEffect(() => { const b = row.current, a = b?.querySelector('[aria-pressed=true]'); if (a) b.scrollLeft = a.offsetLeft - b.offsetLeft - (b.clientWidth - a.offsetWidth) / 2 }, [fc.setup, fc.input.example])
  // the example runs by itself on the first visit
  useEffect(() => { if (fc.meta && !fc.out && !fc.busy) fc.run() }, [fc.meta])
  const reveal = async done => { if (await done && matchMedia('(max-width:900px)').matches) result.current.scrollIntoView() }
  return <><div className="head dark"><div className="in pickfarm"><div><h1>Forecast a farm</h1>
    <p className="lead">Pick an example or enter your own farm. The model draws 200 possible ten‑year futures.</p>
    {fc.setup && <button type="button" className="btn" onClick={fc.clear}>Start with an empty farm</button>}</div>
    {fc.setup && <div className="farms" ref={row} role="group" aria-label="Example farms">{fc.setup.examples.map(x =>
      <button type="button" key={x.id} aria-pressed={fc.input.example === x.id} onClick={() => reveal(fc.pick(x.id))}>
        {PICTURE[x.id] && <img src={PICTURE[x.id]} alt="" width="960" height="600" />}
        <span><b>{x.name}</b><small>{Math.round(x.farm.temp)} °C, {Math.round(x.farm.rainfall).toLocaleString('en')} mm rain</small></span></button>)}</div>}
    </div></div>
    <div className="in tool">
    {!fc.setup ? <div className="msg" role="status">{fc.error || 'Loading the model…'} {fc.error && <button className="btn" onClick={fc.load}>Try again</button>}</div>
      : <div className="work">
        <Inputs fc={fc} reveal={reveal} />
        <div className="result" ref={result} aria-busy={fc.busy}>{fc.out ? <Result fc={fc} />
          : <div className="empty"><h2>{fc.busy ? 'Drawing 200 futures…' : 'No forecast yet'}</h2><p>{fc.busy ? 'This takes a few seconds.' : 'Fill in the farm, then choose Run forecast.'}</p></div>}</div>
      </div>}
  </div></>
}

function Upload({ label, keys, onRows, onError }) {
  async function change(e) {
    const f = e.target.files[0]
    e.target.value = ''
    if (f) try { onRows(await readRows(f, keys)); onError('') } catch (x) { onError(x.message) }
  }
  return <label className="btn file">Upload CSV<input type="file" accept=".csv,.txt,.tsv" aria-label={label} onChange={change} /></label>
}

function Inputs({ fc, reveal }) {
  const { setup, meta, input, edit, setError } = fc
  const [editing, setEditing] = useState(null)
  const control = !!meta?.control
  const cols = useMemo(() => [{ key: 'week', name: 'Week' }, ...setup.chem.map(k => ({ key: k, name: k, group: control ? 0 : undefined })),
    ...(control ? setup.chem.map(k => ({ key: 'ctrl_' + k, name: 'Untreated ' + k, group: 1 })) : [])], [setup, control])
  const wcols = useMemo(() => [{ key: 'quarter', name: 'Quarter' }, ...setup.weather.map(k => ({ key: k, name: WX[k] }))], [setup])
  const setSamples = useCallback(f => edit(p => ({ samples: f(p.samples) })), [edit])
  const setWeather = useCallback(f => edit(p => ({ weather: f(p.weather) })), [edit])
  const keys = cols.map(c => c.key), wkeys = wcols.map(c => c.key)
  const n = input.samples.length, years = yearsIn(input.weather, setup.weather)
  function weatherRows(rows) {
    const w = Array.from({ length: 20 }, (_, i) => ({ quarter: i + 1 }))
    for (const r of rows) {
      const q = Number(r.quarter)
      if (!w[q - 1]) throw Error(`Quarter “${r.quarter}” is not between 1 and 20.`)
      w[q - 1] = { ...r, quarter: q }
    }
    edit({ weather: w })
  }
  const table = (rows, ks) => [ks, ...rows.map(r => ks.map(k => r[k] ?? ''))]
  return <div className="inputs"><form onSubmit={e => { e.preventDefault(); reveal(fc.run()) }}>
    <FarmStage farm={input.farm} />
    <fieldset><legend>1. Farm facts</legend>
      <div className="facts">{(meta?.farm ?? []).map(k => <label key={k}><span><Icon d={ICONS[k]} size={19} />{FACT[k][0]} <small>{FACT[k][1]}</small></span>
        <input type="text" inputMode="decimal" value={input.farm[k] ?? ''} onChange={e => edit(p => ({ farm: { ...p.farm, [k]: e.target.value } }))} /></label>)}</div>
    </fieldset>
    <fieldset><legend>2. Water samples</legend>
      <p className="note">{n ? `${n} visit${n === 1 ? '' : 's'} entered.` : 'None yet. A forecast without samples works, but is wide.'} Drainage water from 1 metre depth.</p>
      <div className="row"><Upload label="Upload water samples as CSV" keys={keys} onRows={r => edit({ samples: r })} onError={setError} />
        <button type="button" className="btn" onClick={() => setEditing('samples')}>Edit table</button>
        <button type="button" className="quiet" onClick={() => save('stonesink_samples.csv', table(input.samples, keys))}>Download CSV</button></div>
      <label className="unit">Unit <select value={input.units} onChange={e => edit({ units: e.target.value })}><option>mmol/L</option><option>mg/L</option></select>
        <span className="note">{input.units === 'mg/L' ? 'Alk as CaCO₃, Si as silicon' : 'Alk in meq/L'}</span></label>
    </fieldset>
    <fieldset><legend>3. Weather</legend>
      <p className="note">{plural(years)} complete. Four full quarters count as one year measured.</p>
      <div className="row"><Upload label="Upload weather as CSV" keys={wkeys} onRows={weatherRows} onError={setError} />
        <button type="button" className="btn" onClick={() => setEditing('weather')}>Edit table</button>
        <button type="button" className="quiet" onClick={() => save('stonesink_weather.csv', table(input.weather, wkeys))}>Download CSV</button></div>
    </fieldset>
    {fc.error && <div className="msg bad" role="alert">{fc.error}</div>}
    <button className="btn go wide" disabled={fc.busy || !meta}>{fc.busy ? 'Drawing futures…' : 'Run forecast'}</button>
    <details><summary>Advanced: choose a model</summary>
      <label className="pick">Model <select value={fc.model} onChange={e => fc.setModel(e.target.value)}>{setup.models.map((m, i) =>
        <option key={m.name} value={m.name}>{i ? '' : 'Recommended: '}{m.model === 'flow' ? 'Generative' : 'Bell curve'}, {m.encoder === 'gru' ? 'GRU' : 'Transformer'} ({m.name}, epoch {m.epoch})</option>)}</select></label>
    </details>
  </form>
    {editing === 'samples' && <DataTable title="Water samples" note="One row per visit. Leave a cell blank if it was not measured. You can paste cells from Excel."
      rows={input.samples} cols={cols} groups={control ? GROUPS : null} onChange={setSamples} onClose={() => setEditing(null)} canAdd />}
    {editing === 'weather' && <DataTable title="Weather" note="Totals for each 13-week quarter since the rock was spread. You can paste cells from Excel."
      rows={input.weather} cols={wcols} onChange={setWeather} onClose={() => setEditing(null)} />}
  </div>
}

function Result({ fc }) {
  const { out: { res, truth, weeks }, used, setUsed } = fc
  const [mode, setMode] = useState('cumulative'), [futures, setFutures] = useState(false), [fixed, setFixed] = useState(false)
  const [solid, setSolid] = useState(true), [flat, setFlat] = useState(false), three = solid && !flat          // flat: this browser cannot draw 3D
  const net = res.model.target === 'net', word = net ? 'Net removal' : 'Carbon export'
  const D = res.years[used], [lo, , mid, , hi] = D.late
  const truthLate = truth && fmt(sum(truth, 20))
  const top = Math.max(...res.years.map(y => y.late[4]), truth ? sum(truth, 20) : 0), low = Math.min(0, ...res.years.map(y => y.late[0]))
  const at = v => `${100 * (v - low) / (top - low || 1)}%`
  const downloads = {
    summary: () => save(`stonesink_forecast_${D.years}y.csv`, [['quarter', ...['cumulative', 'quarter'].flatMap(m => res.quantiles.map(q => `${m}_p${Math.round(q * 100)}`))],
      ...Array.from({ length: 40 }, (_, i) => [i + 1, ...D.cumulative.map(b => b[i]), ...D.quarter.map(b => b[i])])]),
    paths: () => save(`stonesink_futures_${D.years}y.csv`, [['future', ...Array.from({ length: 40 }, (_, i) => `q${i + 1}`)], ...D.paths.map((p, i) => [i + 1, ...p])]),
  }
  let run = 0
  const trueTotal = truth?.map(v => run += v)
  return <div className={fc.busy ? 'busy' : ''}>
    {fc.stale && !fc.busy && <div className="msg" role="status">The farm or model changed after this forecast. Run it again to update.</div>}
    <div className="verdict dark"><h2 className="answer" aria-live="polite">In years 6 to 10, {net ? 'the rock on this farm will likely remove' : 'this farm’s drainage will likely carry away'} <b>{fmt(lo)} to {fmt(hi)} t CO₂/ha</b>.</h2>
    <p className="note">90% of the futures fall in this range, and the middle one is {fmt(mid)}.{truth && ` The simulator’s true value is ${truthLate}.`} {net
      ? 'Net removal is the treated field minus the same field without rock.' : 'This includes a little carbon the soil would release without rock.'}</p></div>
    <div className="row top3d"><YearSlider years={res.years} used={used} onChange={setUsed} />
      {!flat && <div className="seg" role="group" aria-label="View">{[[true, '3D futures'], [false, 'Exact chart']].map(([v, t]) => <button key={t} aria-pressed={solid === v} onClick={() => setSolid(v)}>{t}</button>)}</div>}</div>
    {three ? <><Futures3D {...{ years: res.years, used, mode, truth, fixed }} label={word} onFail={() => setFlat(true)} />
      <div className="legend"><span><i className="kmid" />One ribbon is one future</span>{truth && <span><i className="ktruth" />Simulator’s true value</span>}<span>Highest totals at the back. Drag to turn.</span></div></>
      : <><FanChart {...{ years: res.years, used, mode, truth, weeks, futures, fixed }} label={word} />
        <Legend truth={!!truth} futures={futures} weeks={weeks.length > 0} /></>}
    <div className="row options">
      <div className="seg" role="group" aria-label="Chart shows">{[['cumulative', 'Running total'], ['quarter', 'Each quarter']].map(([m, t]) =>
        <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>{t}</button>)}</div>
      {!three && <label className="check"><input type="checkbox" checked={futures} onChange={e => setFutures(e.target.checked)} />Show single futures</label>}
      <label className="check"><input type="checkbox" checked={fixed} onChange={e => setFixed(e.target.checked)} />Same scale for every year</label>
    </div>
    <h2>Does more measuring help?</h2>
    <p className="note">{word} in years 6 to 10, which no measurement has seen. {truth && 'The dark line is the simulator’s true value.'}</p>
    <table className="ranges"><thead><tr><th>Years measured</th><th className="bar"><span className="sr">Range drawn</span></th><th>90% range, t CO₂/ha</th></tr></thead>
      <tbody>{res.years.map((y, i) => <tr key={y.years} aria-current={i === used || undefined}><td>{y.years}</td>
        <td className="bar" aria-hidden="true"><div><i style={{ left: at(y.late[0]), right: `calc(100% - ${at(y.late[4])})` }} /><b style={{ left: at(y.late[2]) }} />{truth && <u style={{ left: at(sum(truth, 20)) }} />}</div></td>
        <td>{fmt(y.late[0])} to {fmt(y.late[4])}</td></tr>)}</tbody></table>
    {res.warnings.length > 0 && <div className="msg"><b>Read this forecast with care</b><ul>{res.warnings.map(w => <li key={w}>{w}</li>)}</ul></div>}
    <details><summary>Numbers by year</summary><div className="scroll"><table className="tab"><thead><tr><th>End of year</th><th>Low (5%)</th><th>Middle</th><th>High (95%)</th>{truth && <th>True value</th>}</tr></thead>
      <tbody>{Array.from({ length: 10 }, (_, i) => { const q = 4 * i + 3, c = D.cumulative; return <tr key={i}><td>{i + 1}</td><td>{fmt(c[0][q])}</td><td>{fmt(c[2][q])}</td><td>{fmt(c[4][q])}</td>{truth && <td>{fmt(trueTotal[q])}</td>}</tr> })}</tbody></table></div></details>
    <div className="row"><button className="btn" onClick={downloads.summary}>Download summary CSV</button><button className="btn" onClick={downloads.paths}>Download all {D.paths.length} futures</button></div>
    <p className="note">This model learned from simulated farms only. <Link to="/about#limits">Read the limits</Link></p>
  </div>
}
