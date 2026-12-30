import { useEffect, useRef, useState } from 'react'
import useWidth from '../useWidth.js'
import { useMotion } from './Topic.jsx'
import { farms } from '../../about.json'

const PAD = 8            // spare pixels around the drawing, so a dot at the very edge still fits
const N = farms.group.length, GROUP = [...farms.group].map(Number), COUNT = [0, 1, 2, 3].map(g => GROUP.filter(x => x === g).length)
const NAME = ['Training', 'Validation', 'Test', 'Monsoon'], COLOR = ['#17693c', '#2c68ab', '#10261a', '#f0660a']
const VIEWS = [['crowd', 'All farms'], ['climate', 'By climate'], ['use', 'By use']]
const T = [0, 32], P = [300, 2600]         // axes, °C and mm a year

/** Where every dot goes in each view, plus the words around them. */
function plan(view, W, H) {
  const x = new Float32Array(N), y = new Float32Array(N), words = []
  if (view === 'crowd') {
    const R = Math.min(W * .46, H * .47)
    for (let i = 0; i < N; i++) { const r = R * Math.sqrt((i + .5) / N), a = i * 2.39996; x[i] = W / 2 + r * Math.cos(a) * Math.min(1.7, W * .47 / R); y[i] = H / 2 + r * Math.sin(a) }
  } else if (view === 'climate') {
    const L = 52, B = 44, X = t => L + (W - L - 14) * (t - T[0]) / (T[1] - T[0]), Y = p => H - B - (H - B - 14) * (p - P[0]) / (P[1] - P[0])
    for (let i = 0; i < N; i++) { x[i] = X(farms.temp[i]); y[i] = Y(farms.rain[i]) }
    const axes = { L, bottom: H - B, box: [X(22), 6, W - 6, Y(1400)] }
    for (const t of [0, 10, 20, 30]) words.push({ text: `${t} °C`, x: X(t), y: H - B + 16 })
    for (const p of [500, 1000, 1500, 2000, 2500]) words.push({ text: p.toLocaleString('en'), x: L - 24, y: Y(p) })
    words.push({ text: 'Yearly temperature and rain (mm)', x: W / 2, y: H - 8 }, { text: W < 640 ? 'Monsoon, held out' : 'Monsoon: hot and wet, held out', x: (X(22) + W - 6) / 2, y: 22, cls: 'pill' })
    return { x, y, words, axes }
  } else {
    const at = [0, 0, 0, 0], narrow = W < 640
    if (narrow) {
      const head = 30, p = Math.sqrt((H - 4 * head - 8) * W / N) * .97, C = Math.floor(W / p), top = []
      let yy = 0
      COUNT.forEach((n, g) => { words.push({ text: `${NAME[g]} ${n.toLocaleString('en')}`, x: 0, y: yy + 16, cls: 'start' }); top[g] = yy + head; yy = top[g] + Math.ceil(n / C) * p })
      for (let i = 0; i < N; i++) { const g = GROUP[i], k = at[g]++; x[i] = (k % C + .5) * p; y[i] = top[g] + (Math.floor(k / C) + .5) * p }
    } else {
      const gap = 44, head = 58, h = H - head - 4, p = Math.sqrt((W - 3 * gap - 8) * h / N) * .972, R = Math.floor(h / p), left = []
      let xx = 0
      COUNT.forEach((n, g) => { left[g] = xx; words.push({ text: NAME[g], big: n.toLocaleString('en'), x: xx, y: 24, cls: 'start' }); xx += Math.ceil(n / R) * p + gap })
      for (let i = 0; i < N; i++) { const g = GROUP[i], k = at[g]++; x[i] = left[g] + (Math.floor(k / R) + .5) * p; y[i] = head + (k % R + .5) * p }
    }
  }
  return { x, y, words }
}

/** The pixels of one dot: [dx, dy, coverage]. Writing pixels is far lighter than 5,000 circles in every frame. */
function stamp(r) {
  const out = [], R = Math.ceil(r)
  for (let y = -R; y <= R; y++) for (let x = -R; x <= R; x++) { const a = Math.min(1, Math.max(0, r + .5 - Math.hypot(x, y))); if (a > .05) out.push([x, y, a]) }
  return out
}
const RGB = COLOR.map(c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)))

export default function Farms() {
  const [ref, W] = useWidth(), H = W < 640 ? 400 : 420, canvas = useRef(null), now = useRef(null), [view, setView] = useState('crowd'), touched = useRef(false), { moving, live } = useMotion()
  const goal = W ? plan(view, W, H) : null
  useEffect(() => { if (live && !touched.current) { const t = setTimeout(() => { if (!touched.current) { touched.current = true; setView('climate') } }, 900); return () => clearTimeout(t) } }, [live])
  useEffect(() => {
    if (!W) return
    const c = canvas.current, k = Math.min(2, devicePixelRatio), g = c.getContext('2d'), to = plan(view, W, H), r = W < 640 ? 1.55 : 2.3, dot = stamp(r * k), w = Math.round(W * k) + 2 * PAD, h = Math.round(H * k) + 2 * PAD, img = new ImageData(w, h), px = new Uint32Array(img.data.buffer), hold = document.createElement('canvas'), ink2d = hold.getContext('2d')
    c.width = w - 2 * PAD; c.height = h - 2 * PAD; hold.width = w; hold.height = h
    const old = now.current, from = old && old.W === W && moving ? { x: old.x.slice(), y: old.y.slice() } : to, start = performance.now(), cur = now.current = { W, x: new Float32Array(N), y: new Float32Array(N) }
    let id
    const draw = t => {
      const e = from === to ? 9 : (t - start) / 1000
      g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, W, H)
      if (to.axes && e > .6) {
        const { L, bottom, box } = to.axes; g.globalAlpha = Math.min(1, (e - .6) * 2)
        g.strokeStyle = '#10261a40'; g.beginPath(); g.moveTo(L, 8); g.lineTo(L, bottom); g.lineTo(W - 6, bottom); g.stroke()
        g.fillStyle = '#ff7a1a1c'; g.fillRect(box[0], box[1], box[2] - box[0], box[3] - box[1]); g.setLineDash([5, 5]); g.strokeStyle = '#b84300'; g.strokeRect(box[0], box[1], box[2] - box[0], box[3] - box[1]); g.setLineDash([]); g.globalAlpha = 1
      }
      px.fill(0)
      for (const q of [0, 1, 2, 3]) {
        const [R, G, B] = RGB[q], full = q || view !== 'climate' ? 235 : 160, step = Int32Array.from(dot, d => d[1] * w + d[0]), ink = Uint32Array.from(dot, d => Math.round(d[2] * full) << 24 | B << 16 | G << 8 | R)
        for (let i = 0; i < N; i++) {
          if (GROUP[i] !== q) continue
          const s = Math.min(1, Math.max(0, (e - (i % 97) / 97 * .45) / 1)), m = s < .5 ? 4 * s ** 3 : 1 - (2 - 2 * s) ** 3 / 2
          const x = cur.x[i] = from.x[i] + (to.x[i] - from.x[i]) * m, y = cur.y[i] = from.y[i] + (to.y[i] - from.y[i]) * m
          const at = (Math.round(y * k) + PAD) * w + Math.round(x * k) + PAD
          for (let j = 0; j < step.length; j++) { const p = at + step[j], v = ink[j]; if (v >>> 24 > 150 || v >>> 24 > px[p] >>> 24) px[p] = v }
        }
      }
      ink2d.putImageData(img, 0, 0); g.drawImage(hold, -PAD / k, -PAD / k, w / k, h / k)
      if (e < 1.5) id = requestAnimationFrame(draw)
    }
    draw(performance.now())
    return () => cancelAnimationFrame(id)
  }, [view, W, H])
  return <div className="farmsviz">
    <div className="row spread"><div className="seg" role="group" aria-label="Sort the farms">{VIEWS.map(([v, t]) => <button key={v} aria-pressed={v === view} onClick={() => { touched.current = true; setView(v) }}>{t}</button>)}</div>
      <div className="legend">{NAME.map((n, i) => <span key={n}><i className="dot" style={{ background: COLOR[i] }} />{n}</span>)}</div></div>
    <div className="dots" ref={ref} style={{ height: H }}><canvas ref={canvas} style={{ width: W, height: H }} role="img" aria-label={`5,000 dots, one per simulated farm: ${NAME.map((n, i) => `${COUNT[i].toLocaleString('en')} ${n.toLowerCase()}`).join(', ')}. The monsoon farms are the ones at 22 degrees or warmer with at least 1,400 millimetres of rain.`} />
      <div key={view} aria-hidden="true">{goal?.words.map((w, i) => <span key={i} className={w.cls} style={{ left: w.x, top: w.y }}>{w.big && <b>{w.big}</b>}{w.text}</span>)}</div></div>
  </div>
}
