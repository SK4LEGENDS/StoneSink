import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import ScoreChart from '../components/ScoreChart.jsx'
import { SITE } from '../site.js'

const SECTIONS = [['problem', 'The problem'], ['question', 'Our question'], ['data', 'The data'], ['model', 'The model'], ['results', 'Results'], ['limits', 'Limits'], ['sources', 'Team and sources']]

export default function About({ setup }) {
  const [here, setHere] = useState('problem')
  useEffect(() => {
    const onScroll = () => {
      const end = innerHeight + scrollY >= document.documentElement.scrollHeight - 4
      const passed = SECTIONS.filter(([id]) => document.getElementById(id).getBoundingClientRect().top < 160)
      setHere(end ? 'sources' : passed.at(-1)?.[0] ?? 'problem')
    }
    onScroll()
    addEventListener('scroll', onScroll, { passive: true })
    return () => removeEventListener('scroll', onScroll)
  }, [])
  const old = setup?.models[0]?.target === 'export'
  return <><div className="head dark"><div className="in"><h1>About StoneSink</h1>
    <p className="lead">A deep learning project on one question: how long must we measure a field before we can trust a ten‑year carbon forecast?</p></div></div>
    <div className="in about">
    <div className="cols">
      <nav className="toc" aria-label="On this page">{SECTIONS.map(([id, t]) => <a key={id} href={'#' + id} aria-current={here === id ? 'true' : undefined}>{t}</a>)}</nav>
      <article>
        <section id="problem"><h2>The problem</h2>
          <p>Rain takes CO₂ from the air and soil and reacts with rock, very slowly. Crushing basalt and spreading it on farmland speeds this up. It is called enhanced rock weathering. The captured carbon leaves with the drainage water.</p>
          <p>Projects that sell carbon credits must show how much CO₂ they removed. Measuring one field for ten years is expensive, so a reliable forecast from a short record would help.</p></section>
        <section id="question"><h2>Our question</h2>
          <blockquote>In simulated rock weathering with unknown soil properties, how many years of sparse, noisy monitoring does a generative model need for reliable ten-year carbon forecasts? Does the answer hold in a climate it has never seen?</blockquote>
          <p>In a quick literature search, we found no earlier study that asks this.</p></section>
        <section id="data"><h2>The data</h2>
          <p>We have no ten-year field records to learn from, so we simulate farms with PHREEQC, a chemistry program from the US Geological Survey. Each of 5,000 farms is a one-metre soil column, simulated week by week with and without rock. The difference is the net removal.</p>
          <table className="tab groups"><thead><tr><th>Group</th><th>Farms</th><th>Use</th></tr></thead><tbody>
            <tr><td>Training</td><td>3,383</td><td>The model learns from these</td></tr>
            <tr><td>Validation</td><td>390</td><td>For choosing settings</td></tr>
            <tr><td>Test</td><td>449</td><td>Opened once, at the end</td></tr>
            <tr><td>Monsoon</td><td>778</td><td>Hot, wet climate never used in training</td></tr></tbody></table>
          <p>The model sees what a real project might have: a visit every four weeks, a fifth of visits missed and 10% lab error. It never sees the hidden soil properties or the weather after measuring stops.</p></section>
        <section id="model"><h2>The model</h2>
          <ol className="flow" aria-label="How the model works">
            <li><b>Measurements</b>Farm facts, water samples and weather so far</li>
            <li><b>Encoder</b>A Transformer or GRU reads them, gaps included</li>
            <li><b>Generator</b>Flow matching turns random noise into one possible future</li>
            <li><b>200 futures</b>Forty quarters each, which together give the range</li></ol>
          <p>The generator runs once per future and starts from different noise each time. All forty quarters are drawn together, so errors do not pile up week after week. The network has just under a million parameters, and we train it from scratch.</p></section>
        <section id="results"><h2>Results</h2><Results /></section>
        <section id="limits"><h2>Limits</h2>
          <ul>
            <li><b>Everything is simulated.</b> The answers hold inside this simulator. They are not advice for a real field.</li>
            <li><b>Some ranges are our assumptions.</b> These include reaction speed, natural carbonate, lime, and how often samples are missed.</li>
            <li><b>Real projects mostly test soil.</b> Our model reads drainage water, which is harder to collect.</li>
            <li><b>The simulator is simple.</b> It has no crops or fertiliser, and it holds soil water content fixed.</li>
            {old && <li><b>The forecast page runs an earlier model.</b> It predicts all carbon leaving in the drainage, not net removal. Its training was cut short.</li>}
          </ul></section>
        <section id="sources"><h2>Team and sources</h2>
          {SITE.team.length > 0 && <p>{SITE.team.join(', ')}</p>}
          {(SITE.course || SITE.college) && <p>{[SITE.course, SITE.college].filter(Boolean).join(', ')}</p>}
          <p>The code is on <a href={SITE.github}>GitHub</a>.</p>
          <ul>
            <li><a href="https://doi.org/10.1073/pnas.2319436121">Enhanced weathering in the US Corn Belt delivers carbon removal with agronomic benefits</a>, Beerling et al., PNAS, 2024. We calibrated the simulator on this trial.</li>
            <li><a href="https://isometric.com/writing-articles/setting-the-bar-for-model-based-enhanced-weathering-quantification">Isometric’s rules for models in enhanced weathering</a>. They cover unmeasured fields, not future years.</li>
            <li><a href="https://www.usgs.gov/software/phreeqc-version-3">PHREEQC version 3</a>, US Geological Survey.</li>
            <li><a href="https://arxiv.org/abs/2210.02747">Flow Matching for Generative Modeling</a>, Lipman et al., 2022.</li>
          </ul>
          <p><Link className="btn go" to="/forecast">Try the forecast</Link></p></section>
      </article>
    </div>
  </div></>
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
