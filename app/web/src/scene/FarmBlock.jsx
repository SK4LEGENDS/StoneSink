import { useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import Soil, { Flow, H, soilUniforms } from './Soil.jsx'

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x))
const PH = [[3.5, '#d9541e'], [5, '#e3a53c'], [6.500, '#86b04c'], [8, '#2f7f8c']].map(([v, c]) => [v, new THREE.Color(c)])
function phColor(v, out) {
  let i = 0; while (i < PH.length - 2 && v > PH[i + 1][0]) i++
  return out.lerpColors(PH[i][1], PH[i + 1][1], clamp((v - PH[i][0]) / (PH[i + 1][0] - PH[i][0])))
}

/** Farm facts -> what the block shows. An empty box shows no rock or rain, and mild defaults for the rest. */
export function look(farm) {
  const n = (k, d) => { const s = String(farm[k] ?? '').trim(), x = Number(s); return s && Number.isFinite(x) ? x : d }
  return { uDose: clamp(n('app_rate', 0) / 100), uGrain: .5 + 1.3 * clamp(Math.log(Math.max(n('grain_size', 70), 1) / 10) / Math.log(50)), uRain: clamp(n('rainfall', 0) / 2500), uWarm: clamp(n('temp', 14) / 28), ph: n('soil_ph', null) }
}

function World({ farm, moving, light, drag }) {
  const { invalidate, size, camera } = useThree(), table = useRef(null), rim = useRef(null)
  const u = useMemo(() => soilUniforms({ uFall: 1, uMix: 1, uBind: 1, uAround: 1, uDose: 0 }), [])
  const goal = useRef(null), tint = useMemo(() => new THREE.Color('#cdd6cc'), [])
  goal.current = look(farm)
  useEffect(() => { invalidate() }, [farm, invalidate])
  useFrame((_, raw) => {
    const dt = Math.min(raw, .05), k = moving ? 1 - Math.exp(-dt * 4) : 1, g = goal.current
    for (const n of ['uDose', 'uGrain', 'uRain', 'uWarm']) u[n].value += (g[n] - u[n].value) * k
    u.uWet.value = u.uRain.value
    if (moving) { u.uTime.value += dt; if (!drag.current.held) drag.current.spin += dt * .22 }
    const s = u.uSpin.value = table.current.rotation.y = drag.current.spin
    g.ph === null ? tint.set('#cdd6cc') : phColor(g.ph, tint)
    rim.current.color.lerp(tint, k)
    const far = 20 * Math.max(1, 1.2 / (size.width / size.height))
    camera.position.set(0, far * .3, far * .954); camera.lookAt(0, -1.75, 0)
    return s
  })
  return <>
    <hemisphereLight args={['#ffffff', '#8a957c', 2]} /><directionalLight position={[5, 8, 5]} intensity={2} color="#fff3da" />
    <group ref={table}>
      <Soil u={u} light={light} /><Flow u={u} light={light} gas={false} />
      <mesh position={[0, -H - .16, 0]}><cylinderGeometry args={[4.25, 4.25, .24, 96]} /><meshStandardMaterial color="#f4f6ef" roughness={.7} /></mesh>
      <mesh position={[0, -H - .16, 0]} rotation-x={Math.PI / 2}><torusGeometry args={[4.27, .13, 14, 120]} /><meshStandardMaterial ref={rim} color="#cdd6cc" roughness={.45} /></mesh>
      {Array.from({ length: 24 }, (_, i) => <mesh key={i} position={[Math.sin(i * Math.PI / 12) * 4, -H - .035, Math.cos(i * Math.PI / 12) * 4]} rotation-y={i * Math.PI / 12}><boxGeometry args={[.035, .02, i % 6 ? .16 : .34]} /><meshBasicMaterial color="#50645a" /></mesh>)}
    </group>
  </>
}

export default function FarmBlock({ farm, moving }) {
  const box = useRef(null), drag = useRef({ spin: -.5, held: false, x: 0 }), kick = useRef(null), [seen, setSeen] = useState(true)
  const [light] = useState(() => matchMedia('(max-width:900px),(pointer:coarse)').matches)
  useEffect(() => { const o = new IntersectionObserver(([e]) => setSeen(e.isIntersecting)); o.observe(box.current); return () => o.disconnect() }, [])
  const down = e => { drag.current.held = true; drag.current.x = e.clientX; e.currentTarget.setPointerCapture(e.pointerId) }
  const move = e => { const d = drag.current; if (d.held) { d.spin += (e.clientX - d.x) * .01; d.x = e.clientX; kick.current?.() } }
  const up = () => { drag.current.held = false }
  return <div ref={box} className="turn" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}>
    <Canvas dpr={[1, light ? 1.25 : 1.75]} frameloop={seen && moving ? 'always' : 'demand'} camera={{ fov: 30, near: .1, far: 60 }} gl={{ antialias: true, alpha: true }} flat onCreated={s => { kick.current = s.invalidate }}>
      <World {...{ farm, moving, light, drag }} />
    </Canvas>
  </div>
}
