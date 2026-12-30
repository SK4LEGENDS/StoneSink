import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import ScoreChart from '../components/ScoreChart.jsx'
import Topic from '../components/about/Topic.jsx'
import Flow from '../components/about/Flow.jsx'
import Farms from '../components/about/Farms.jsx'
import Noise from '../components/about/Noise.jsx'
import { HowLong, Record, Twin, Visits } from '../components/about/Visuals.jsx'
import { Icon, ICONS } from '../lib/icons.jsx'
import { SITE } from '../site.js'

const TOPICS = [['problem', 'The problem'], ['question', 'Our question'], ['data', 'The data'], ['model', 'The model'], ['results', 'Results'], ['limits', 'Limits'], ['sources', 'Team and sources']]
const WATER = 'M12 3c4 5 6 7.5 6 11a6 6 0 0 1-12 0c0-3.5 2-6 6-11z', DOTS = 'M5 6h.01M12 4h.01M19 7h.01M7 12h.01M14 11h.01M20 14h.01M4 18h.01M11 19h.01M17 20h.01'
const PROBLEM = [
  { icon: ICONS.rainfall, name: 'Rain and CO₂', text: 'Rain takes CO₂ from the air and soil and turns slightly acid.' },
  { icon: ICONS.app_rate, name: 'Crushed basalt', text: 'The acid dissolves the rock. Small grains react faster than whole rock.' },
  { icon: WATER, name: 'Drainage water', text: 'The captured carbon leaves the field in the water.' },
  { icon: 'M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3M7.500 15h9', name: 'Samples', text: 'Lab tests of that water show how much carbon was removed.' },
  { icon: 'M6 3h9l4 4v14H6zM9 12l2 2 4-4M9 18h6', name: 'Carbon credit', text: 'Projects can only sell what they can show.', cls: 'goal' }]
const CLIMATE = [
  { icon: ICONS.temp, name: 'Known climates', text: '3,383 training farms: cool, mild, or hot and dry.' },
  { icon: 'M12 3v4M12 17v4M3 12h4M17 12h4M8 8h8v8H8z', name: 'Model', text: 'Learns how measurements relate to the next ten years.' },
  { icon: ICONS.rainfall, name: 'Monsoon', text: '778 farms at 22 °C or more with at least 1,400 mm of rain. Never used in training.', cls: 'goal' }]
const MODEL = [
  { icon: 'M4 5h16v14H4zM4 10h16M9 5v14', name: 'Measurements', text: 'Farm facts, water samples and weather so far' },
  { icon: 'M4 5l6 7-6 7M11 5l6 7-6 7', name: 'Encoder', text: 'A Transformer or GRU reads them, gaps included' },
  { icon: DOTS, name: 'Generator', text: 'Flow matching turns random noise into one possible future' },
  { icon: 'M3 18C9 16 14 11 21 4M3 18c7-1 12-4 18-8M3 18c7 0 12-1 18-3', name: '200 futures', text: 'Forty quarters each, which together give the range', cls: 'goal' }]
const LIMITS = [
  ['M4 4h16v12H4zM9 20h6M12 16v4', 'Everything is simulated', 'The answers hold inside this simulator. They are not advice for a real field.'],
  ['M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4', 'Some ranges are our assumptions', 'These include reaction speed, natural carbonate, lime, and how often samples are missed.'],
  [WATER, 'Real projects mostly test soil', 'Our model reads drainage water, which is harder to collect.'],
  [ICONS.app_rate, 'The simulator is simple', 'It has no crops or fertiliser, and it holds soil water content fixed.']]
const SOURCES = [
  ['https://doi.org/10.1073/pnas.2319436121', 'Enhanced weathering in the US Corn Belt delivers carbon removal with agronomic benefits', 'Beerling et al., PNAS, 2024', 'We matched the simulator to this trial’s 2023 preprint. The published result is lower, and our range covers it.'],
  ['https://isometric.com/writing-articles/setting-the-bar-for-model-based-enhanced-weathering-quantification', 'Rules for models in enhanced weathering', 'Isometric', 'They cover unmeasured fields, not future years.'],
  ['https://www.usgs.gov/software/phreeqc-version-3', 'PHREEQC version 3', 'US Geological Survey', 'The chemistry program behind every simulated farm.'],
  ['https://arxiv.org/abs/2210.02747', 'Flow Matching for Generative Modeling', 'Lipman et al., 2022', 'The method our generator uses.']]

export default function About({ setup }) {
  const [here, setHere] = useState('problem'), [moving, setMoving] = useState(() => !matchMedia('(prefers-reduced-motion:reduce)').matches)
  // the topic under a line two fifths down the screen is the current one
  useEffect(() => {
    const o = new IntersectionObserver(es => es.forEach(e => e.isIntersecting && setHere(e.target.id)), { rootMargin: '-40% 0px -60% 0px' })
    TOPICS.forEach(([id]) => o.observe(document.getElementById(id)))
    return () => o.disconnect()
  }, [])
  const old = setup?.models[0]?.target === 'export', limits = old ? [...LIMITS, ['M12 7v5l3 2M12 3a9 9 0 1 0 .01 0z', 'The forecast page runs an earlier model', 'It predicts all carbon leaving in the drainage, not net removal. Its training was cut short.']] : LIMITS
  return <div className={'aboutpage' + (moving ? '' : ' held')}>
    <div className="head dark"><div className="in"><h1>About StoneSink</h1>
      <p className="lead">A deep learning project on one question: how long must we measure a field before we can trust a ten‑year carbon forecast?</p></div></div>
    <div className="aboutcols"><aside className="toc"><nav aria-label="On this page">{TOPICS.map(([id, t]) => <a key={id} href={'#' + id} aria-current={here === id ? 'true' : undefined}>{t}</a>)}</nav>
      <button onClick={() => setMoving(!moving)}>{moving ? 'Pause motion' : 'Play motion'}</button></aside>
    <div className="topiclist">
    <Topic id="problem" title="The problem" moving={moving}>
      <p className="lead">Spreading crushed basalt on farmland speeds up a natural reaction that captures CO₂. It is called enhanced rock weathering. The hard part is showing how much carbon it removed.</p>
      <Flow items={PROBLEM} label="From rain to a carbon credit" />
      <Visits />
    </Topic>

    <Topic id="question" title="Our question" tone="tint" moving={moving}>
      <blockquote>In simulated rock weathering with unknown soil properties, how many years of sparse, noisy monitoring does a generative model need for reliable ten-year carbon forecasts? Does the answer hold in a climate it has never seen?</blockquote>
      <div className="two"><div className="card"><h3>How many years are enough?</h3><HowLong /><p className="note">The model’s 90% range for years 6 to 10 on one simulated farm, as more years are measured.</p></div>
        <div className="card"><h3>Does it hold in a new climate?</h3><Flow items={CLIMATE} label="Training climates, then a new one" cls="slim" /><p className="note">The monsoon farms stay closed until every choice is fixed.</p></div></div>
      <p>In a quick literature search, we found no earlier study that asks this.</p>
    </Topic>

    <Topic id="data" title="The data" moving={moving}>
      <p className="lead">We have no ten-year field records to learn from, so we simulate farms with PHREEQC, a chemistry program from the US Geological Survey.</p>
      <div className="two wideleft"><Twin /><p>Each of 5,000 farms is a one-metre soil column, simulated week by week with and without rock. The difference between the two is the net removal. Orange drops stand for the extra carbon that rock puts in the water.</p></div>
      <h3>5,000 farms, one dot each</h3>
      <Farms />
      <p className="note">Training farms teach the model, and validation farms help us choose settings. Test and monsoon farms are opened once, at the end.</p>
      <h3>What the model gets to see</h3>
      <div className="two"><Record /><div className="sees"><div><b>It sees</b><ul><li>Rock dose, grain size and soil pH</li><li>Rain, temperature and drainage so far</li><li>Water samples with 10% lab error</li></ul></div>
        <div className="not"><b>It never sees</b><ul><li>The hidden soil properties</li><li>Weather after measuring stops</li><li>The exact, noise-free chemistry</li></ul></div></div></div>
    </Topic>

    <Topic id="model" title="The model" tone="deep dark" moving={moving}>
      <Flow items={MODEL} label="How the model works" />
      <div className="two model"><Noise /><div className="stack"><p>The generator runs once per future and starts from different noise each time. All forty quarters are drawn together, so errors do not pile up week after week.</p>
        <p>The network has just under a million parameters, and we train it from scratch.</p></div></div>
    </Topic>

    <Topic id="results" title="Results" moving={moving}><Results /></Topic>

    <Topic id="limits" title="Limits" tone="tint" moving={moving}>
      <ul className="limits">{limits.map(([d, t, x]) => <li key={t}><span className="badge"><Icon d={d} size={26} /></span><b>{t}</b><p>{x}</p></li>)}</ul>
    </Topic>

    <Topic id="sources" title="Team and sources" moving={moving}>
      {SITE.team.length > 0 && <p className="lead">{SITE.team.join(', ')}</p>}
      {(SITE.course || SITE.college) && <p>{[SITE.course, SITE.college].filter(Boolean).join(', ')}</p>}
      <ul className="refs">{SOURCES.map(([url, t, by, why]) => <li key={url}><a href={url}>{t}</a><span>{by}</span><p>{why}</p></li>)}</ul>
      <div className="row"><Link className="btn go big" to="/forecast">Try the forecast</Link><a className="btn big" href={SITE.github}>Code on GitHub</a></div>
    </Topic>
    </div></div>
  </div>
}

const LIMIT = .25, COVER = [.85, .95]
function describe(name) {
  if (name === 'xgboost') return ['XGBoost', 'xgb']
  if (name === 'current rate') return ['Current rate continues', 'rate']
  const enc = name.includes('gru') ? 'GRU' : 'Transformer'
  return [`${name.includes('flow') ? 'Generative' : 'Bell curve'}, ${enc}`, `${name.includes('flow') ? 'gen' : 'bell'}${enc === 'GRU' ? ' dash' : ''}`]
}

function Results() {
  const [d, setD] = useState(null), [control, setControl] = useState(false)
  useEffect(() => { fetch('/api/scores').then(r => r.json()).then(setD).catch(() => setD({ kind: null, down: true })) }, [])
  if (!d) return <p role="status">Loading the scores…</p>
  if (!d.kind) return <p>{d.down ? 'The scores could not be loaded. Is the app server running?' : 'No scores yet. They appear here after the models are evaluated.'}</p>
  const by = {}, hasControl = Object.keys(d.scores).some(k => k.endsWith('+control'))
  for (const [k, v] of Object.entries(d.scores)) {
    const [name, label] = k.split('|'), y = parseInt(label)
    if (y && hasControl && label.endsWith('+control') !== control) continue
    (by[name] ??= []).push([y, v])
  }
  const rows = Object.entries(by).map(([k, p]) => ({ name: describe(k)[0], cls: describe(k)[1], p: p.sort((a, b) => a[0] - b[0]) }))
    .sort((a, b) => ['gen', 'bell', 'xgb', 'rate'].indexOf(a.cls.split(' ')[0]) - ['gen', 'bell', 'xgb', 'rate'].indexOf(b.cls.split(' ')[0]))
  const pc = v => Math.round(100 * v) + '%'
  const pick = f => rows.map(r => ({ ...r, points: r.p.filter(([, v]) => v[f] !== undefined).map(([y, v]) => [y, v[f]]) })).filter(r => r.points.length)
  const err = pick('error'), cov = pick('cover90'), years = [...new Set(rows.flatMap(r => r.p.map(p => p[0])))].sort((a, b) => a - b)
  const ok = v => v.cover90 !== undefined && v.error <= LIMIT && v.cover90 >= COVER[0] && v.cover90 <= COVER[1]
  return <>
    {d.kind === 'trial' ? <div className="msg"><b>Early trial, not the final result.</b> The networks learned from {d.n_train} farms with fixed soil and were scored on {d.n_eval} others. Small gaps between models may be chance.</div>
      : <p>The networks learned from {d.n_train.toLocaleString('en')} farms. These scores come from {d.n_eval} validation farms. The test and monsoon farms are still closed.</p>}
    <p>We score the carbon in years 6 to 10, which no measurement has seen. We call monitoring “enough” when the error is at most 25% and the 90% ranges hold the truth for 85 to 95% of farms.</p>
    {hasControl && <label className="check"><input type="checkbox" checked={control} onChange={e => setControl(e.target.checked)} />Also sample an untreated plot</label>}
    <div className="legend">{rows.map(r => <span key={r.name}><i className={'s ' + r.cls} />{r.name}</span>)}</div>
    <div className="pair">
      <ScoreChart title="Forecast error" series={err} limit={[LIMIT]} limitLabel="At most 25%" max={Math.max(.7, Math.ceil(10 * Math.max(...err.flatMap(r => r.points.map(p => p[1])))) / 10)} step={.1} />
      <ScoreChart title="Farms inside the 90% range" series={cov} limit={COVER} limitLabel="85 to 95%" min={Math.min(.7, Math.floor(10 * Math.min(...cov.flatMap(r => r.points.map(p => p[1])))) / 10)} max={1} step={.1} />
    </div>
    <div className="scroll" tabIndex={0} role="region" aria-label="Scores table"><table className="tab scores">
      <caption>Error, then coverage. Bold cells meet both limits.</caption>
      <thead><tr><th>Years measured</th>{years.map(y => <th key={y}>{y}</th>)}</tr></thead>
      <tbody>{rows.map(r => <tr key={r.name}><td>{r.name}</td>{years.map(y => { const v = r.p.find(p => p[0] === y)?.[1]; return <td key={y} className={v && ok(v) ? 'ok' : ''}>{v ? pc(v.error) : 'n/a'}{v?.cover90 !== undefined && <small>{pc(v.cover90)}</small>}</td> })}</tr>)}</tbody></table></div>
  </>
}
