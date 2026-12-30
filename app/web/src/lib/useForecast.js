import { useCallback, useEffect, useRef, useState } from 'react'
import { filled } from './format.js'

const DOWN = 'The app server is not answering. Start it with: python app/server.py'
const blankWeather = () => Array.from({ length: 20 }, (_, i) => ({ quarter: i + 1 }))
const EMPTY = { farm: {}, samples: [], weather: blankWeather(), units: 'mmol/L', truth: null, target: null, example: '' }

async function call(url, options) {
  let r, j
  try { r = await fetch(url, options); j = await r.json() } catch { throw Error(DOWN) }
  if (!r.ok) throw Error(j.error)
  return j
}

/** Full years of weather, counted from the start: this sets how long the farm was monitored. */
export function yearsIn(weather, keys) {
  const q = weather.findIndex(r => !keys.every(k => filled(r[k])))
  return Math.floor((q < 0 ? weather.length : q) / 4)
}

export default function useForecast() {
  const [setup, setSetup] = useState(null)
  const [model, setModel] = useState('')
  const [input, setInput] = useState(EMPTY)
  const [out, setOut] = useState(null)              // the forecast and the exact input it came from
  const [used, setUsed] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const seq = useRef(0)

  const load = useCallback(async () => {
    try {
      const s = await call('/api/setup')
      setSetup(s); setError('')
      if (s.models.length) setModel(s.models[0].name)
      else setError('There is no trained model in the runs folder yet. Copy a .pt file there, then reload.')
      const x = s.examples.find(e => e.id === 'high') ?? s.examples[0]
      if (x) setInput(fromExample(x))
    } catch (e) { setError(e.message) }
  }, [])
  useEffect(() => { load() }, [load])

  const meta = setup?.models.find(m => m.name === model)
  /** Any edit by hand means the example's true value no longer belongs to this farm. */
  const edit = useCallback(change => setInput(p => ({ ...p, truth: null, example: '', ...(typeof change === 'function' ? change(p) : change) })), [])
  const pick = id => { const x = setup.examples.find(e => e.id === id); if (x) { const i = fromExample(x); setInput(i); setError(''); return run(i) } }
  const clear = () => { setInput(EMPTY); setError('') }

  async function run(i = input) {
    if (!meta) return
    const me = ++seq.current
    setBusy(true); setError('')
    try {
      const any = keys => r => keys.some(k => filled(r[k]))
      const names = ['week', ...setup.chem, ...(meta.control ? setup.chem.map(k => 'ctrl_' + k) : [])]
      const years = yearsIn(i.weather, setup.weather)
      const res = await call('/api/forecast', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model, farm: i.farm, samples: i.samples.filter(any(names)), weather: i.weather.filter(any(setup.weather)), years, units: i.units }),
      })
      if (me !== seq.current) return
      setOut({ res, input: i, model, truth: i.target === res.model.target ? i.truth : null, weeks: i.samples.map(s => Number(s.week)).filter(w => w > 0 && w <= 260) })
      setUsed(res.years.length - 1)
      return true
    } catch (e) { if (me === seq.current) setError(e.message) } finally { if (me === seq.current) setBusy(false) }
  }
  const stale = !!out && (out.input !== input || out.model !== model)
  return { setup, load, meta, model, setModel, input, edit, pick, clear, run, out, stale, used, setUsed, busy, error, setError }
}

function fromExample(x) {
  return { farm: { ...x.farm }, samples: x.samples.map(r => ({ ...r })), weather: blankWeather().map((r, i) => ({ ...r, ...x.weather[i] })), units: x.units, truth: x.truth ?? null, target: x.target, example: x.id }
}
