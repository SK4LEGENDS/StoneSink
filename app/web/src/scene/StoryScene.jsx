import { useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import Soil, { BOTTLE, Drain, Flow, soilUniforms } from './Soil.jsx'
import Futures, { FAN, yearX } from './Futures.jsx'

const V = (x, y, z) => new THREE.Vector3(x, y, z)
// one camera position and target per scene
const CAMERA = [[V(6.8, 4.6, 13.4), V(0, -1.35, 0)], [V(3.6, 2.6, 10.6), V(0, -.35, 0)], [V(.7, -.75, 5.9), V(.1, -1.15, 2)], [V(5.2, -2, 10.6), V(1.2, -3.55, 1.4)], [V(9.8, .9, 16), V(8.5, -1.75, 0)]]
const TALL = matchMedia('(max-width:759px),(orientation:portrait)')      // same rule as the stacked layout in styles.css
export const LABELS = [
  { text: 'Crushed basalt', at: [-1.6, .25, 1.4], on: [.45, 1.35] }, { text: 'One metre of soil', at: [3, -2.2, 0], on: [0, 1.1] },
  { text: 'CO₂ from the air', at: [1.5, 1.75, 2.2], on: [1.3, 2.25] }, { text: 'Basalt grain', at: [1.55, -.5, 2.1], on: [2.05, 2.95] }, { text: 'Water carrying carbon', at: [-.75, -1.9, 2.2], on: [2.35, 3.1] },
  { text: 'Drain', at: [1.9, -3.5, 2.95], on: [3.05, 3.95] }, { text: 'Water sample', at: [BOTTLE[0] + .4, -4.75, BOTTLE[2]], on: [3.3, 3.95] },
  { text: 'Year 0', at: [yearX(0), FAN.y - .3, 1.9], on: [4.05, 9] }, { text: 'Year 10', at: [yearX(10) - .1, FAN.y - .3, 1.9], on: [4.3, 9] }, { text: 'Measuring stops', years: true, at: [0, FAN.y + 4.5, 0], on: [4.4, 9] },
]
const ramp = (p, a, b) => { const t = Math.min(1, Math.max(0, (p - a) / (b - a))); return t * t * (3 - 2 * t) }

function World({ progress, still, light, labels, onYears }) {
  const { camera, size, setDpr } = useThree(), water = useRef(null), at = useRef(null), time = useRef(3), look = useMemo(() => V(0, 0, 0), []), v = useMemo(() => V(0, 0, 0), []), slow = useRef([0, 0]), years = useRef(1)
  const u = useMemo(() => soilUniforms(), [])
  useFrame((_, raw) => {
    const dt = Math.min(raw, .05), target = progress()
    if (!still) time.current += dt
    if (raw < .25) { const s = slow.current; s[0]++; s[1] += raw; if (s[0] === 60) { if (s[1] / 60 > 1 / 36) setDpr(d => Math.max(.75, d * .8)); slow.current = [0, 0] } }
    // without motion each scene is shown finished, with no travel in between
    const goal = still ? Math.min(4, Math.floor(target)) + .62 : target
    at.current = at.current === null || still ? goal : at.current + (goal - at.current) * (1 - Math.exp(-dt * 6))
    const p = at.current, i = Math.min(4, Math.floor(p)), k = i < 4 ? ramp(p - i, .66, 1) : 0
    const set = (n, x) => { u[n].value = x }
    set('uTime', time.current); set('uFall', still ? 1 : ramp(p, -.1, .62)); set('uMix', ramp(p, 1.05, 1.6)); set('uRain', ramp(p, .85, 1.25) * (1 - ramp(p, 3.75, 4)))
    set('uGas', ramp(p, 1.1, 1.6) * (1 - ramp(p, 3, 3.4))); set('uWet', ramp(p, 1.15, 2.1)); set('uBind', ramp(p, 1.9, 2.4)); set('uPour', ramp(p, 2.95, 3.25) * (1 - ramp(p, 3.85, 4)))
    set('uDraw', still ? +(p > 4) : ramp(p, 3.9, 4.35)); set('uYears', still ? 3 : 1 + 4 * ramp(p, 4.42, 4.92))
    water.current.scale.y = Math.max(.001, ramp(p, 3.15, 3.8))
    const n = Math.round(u.uYears.value); if (n !== years.current) onYears(years.current = n)
    const [a, la] = CAMERA[i], [b, lb] = CAMERA[Math.min(4, i + 1)]
    camera.position.lerpVectors(a, b, k); look.lerpVectors(la, lb, k)
    const { width: w, height: h } = size, tall = TALL.matches, back = tall ? Math.max(1, 1.18 / Math.max(.45, w / h) * .62) : Math.max(1, 1.5 / (w / h))
    const end = i === 4 ? 1 : i === 3 ? k : 0                                                // step back to fit all ten years
    camera.position.sub(look).multiplyScalar(back * (1 + (tall ? .6 : w / h < 1.8 ? .16 : 0) * end)).add(look)
    if (!still) camera.position.x += Math.sin(time.current * .35) * .12
    camera.lookAt(look)
    if (tall) camera.setViewOffset(w, h, 0, h * .17, w, h); else camera.setViewOffset(w, h, -w * .17, 0, w, h)     // leave room for the text
    camera.updateMatrixWorld()
    LABELS.forEach((l, j) => {
      const e = labels.current[j]; if (!e) return
      v.set(...l.at); if (l.years) v.x = yearX(u.uYears.value); v.project(camera)
      const x = (v.x + 1) / 2 * w, y = (1 - v.y) / 2 * h, on = p > l.on[0] && p < l.on[1] && x > (tall ? 34 : w * .36) && x < w - (tall ? 30 : 44) && y > 20 && y < h * (tall ? .6 : .96)
      e.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`; e.style.opacity = on ? 1 : 0
    })
  })
  return <>
    <hemisphereLight args={['#fff6e0', '#6b7a5a', 1.6]} /><directionalLight position={[5, 7, 5]} intensity={2.2} color="#fff0d0" />
    <Soil u={u} light={light} /><Flow u={u} light={light} /><Drain u={u} water={water} /><Futures u={u} />
  </>
}

export default function StoryScene({ progress, still, visible, onYears }) {
  const labels = useRef([]), [light] = useState(() => matchMedia('(max-width:900px),(pointer:coarse)').matches)
  const [loop, setLoop] = useState(false)
  useEffect(() => { setLoop(visible) }, [visible])
  return <div className="stage" aria-hidden="true">
    <Canvas dpr={Math.min(devicePixelRatio, light ? 1.25 : 1.5)} frameloop={loop ? 'always' : 'demand'} camera={{ fov: 30, near: .1, far: 80 }} gl={{ antialias: true, alpha: true, powerPreference: 'high-performance' }} flat>
      <World {...{ progress, still, light, labels, onYears }} />
    </Canvas>
    {LABELS.map((l, i) => <span key={l.text} ref={e => { labels.current[i] = e }}><b>{l.text}</b></span>)}
  </div>
}
