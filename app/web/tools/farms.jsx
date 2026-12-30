import { useMemo } from 'react'
import { createRoot } from 'react-dom/client'
import { Canvas, useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import Field, { Sky } from '../src/scene/Field.jsx'

const W = 960, H = 600
// one camera and one weather look per farm, following its yearly rain and temperature
const LOOK = {
  low: { cam: [-6, 3.2, 9], at: [-9, 1.7, -12], scroll: 3, filter: 'saturate(.42) brightness(1.12) contrast(.94)', wash: ['#c9dcec', .42], rain: 0 },
  middle: { cam: [5, 2.4, 10], at: [2, 1.9, -12], scroll: 21, filter: 'saturate(.95) brightness(.86)', wash: ['#5f7f86', .34], rain: 620 },
  high: { cam: [2, 4.6, 10], at: [7, 1.7, -12], scroll: 40, filter: 'saturate(1.05) brightness(1.1)', wash: ['#ffd89a', .1], rain: 110 },
}
let now = 'low', gl
function Scene() {
  const shared = useMemo(() => ({ uTime: { value: 2 }, uScroll: { value: 0 }, uPx: { value: 1 }, uDrone: { value: new THREE.Vector3(1000, 5, 1000) } }), [])
  useFrame(s => { const l = LOOK[now]; gl = s.gl; shared.uScroll.value = l.scroll; s.camera.position.set(...l.cam); s.camera.lookAt(...l.at) })
  return <><Sky /><Field shared={shared} light={false} /></>
}
createRoot(document.getElementById('root')).render(<Canvas dpr={1} camera={{ fov: 42, near: .1, far: 220 }} gl={{ antialias: true, preserveDrawingBuffer: true, toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 1.25 }}><Scene /></Canvas>)

window.card = async id => {
  now = id; await new Promise(r => setTimeout(r, 1200))
  const c = Object.assign(document.createElement('canvas'), { width: W, height: H }), x = c.getContext('2d'), l = LOOK[id]
  x.filter = l.filter; x.drawImage(gl.domElement, 0, 0, W, H); x.filter = 'none'
  const g = x.createLinearGradient(0, 0, 0, H); g.addColorStop(0, l.wash[0]); g.addColorStop(.75, l.wash[0] + '30')
  x.globalAlpha = l.wash[1] * 2; x.fillStyle = g; x.fillRect(0, 0, W, H)
  x.strokeStyle = '#eef6fb'; x.lineCap = 'round'
  for (let i = 0; i < l.rain; i++) { const n = 12 + 34 * Math.random(), a = Math.random() * W, b = Math.random() * H; x.globalAlpha = .12 + .3 * Math.random(); x.lineWidth = .7 + Math.random(); x.beginPath(); x.moveTo(a, b); x.lineTo(a - n * .16, b + n); x.stroke() }
  return c.toDataURL('image/webp', .82)
}
