import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import { axis, fmt, sum } from '../lib/format.js'

const TOP = 4.3, DEEP = 1.9, Q = 41            // height and half depth of the box; points per ribbon
const running = (p, cum) => { let s = 0; const a = p.map(v => cum ? s += v : v); return [cum ? 0 : a[0], ...a] }
const END = '\n#include <colorspace_fragment>\n'

/** Everything the scene draws for one monitoring length. The scale fits the 90% range; ribbons above it are counted. */
export function shape({ years, used, mode, truth, fixed }) {
  const cum = mode === 'cumulative', pool = fixed ? years : [years[used]], tv = truth && running(truth, cum)
  const max = Math.max(...pool.flatMap(y => y[mode][4])) * 1.25, min = Math.min(0, ...pool.flatMap(y => y[mode][0]))
  const ax = axis(min, Math.max(max, ...(tv ?? [0]))), total = p => sum(p)
  const rows = [...years[used].paths].sort((a, b) => total(b) - total(a)).map(p => running(p, cum))       // highest first, so it is drawn first and stands at the back
  const y = v => TOP * (v - ax.lo) / (ax.hi - ax.lo)
  const above = rows.filter(r => Math.max(...r) > ax.hi).length
  const rank = truth ? years[used].paths.filter(p => total(p) > total(truth)).length / rows.length : 0
  return { rows, tv, y, ax, above, rank }
}

const vertex = /* glsl */`
attribute vec3 aA; attribute vec2 aFrom, aTo; uniform float uMix; varying float vT, vR, vY;
void main(){ vec2 yz = mix(aFrom, aTo, uMix); vT = aA.x; vR = aA.y; vY = yz.x;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(aA.x * 10., yz.x + aA.z, yz.y, 1.); }`
const ribbon = /* glsl */`
uniform float uDraw; varying float vT, vR, vY;
void main(){ if (vT > uDraw || vY < -.4) discard; float mid = 1. - abs(vR - .5) * 2., tip = smoothstep(.05, 0., uDraw - vT) * step(uDraw, .999);
  vec3 c = mix(mix(vec3(.12,.42,.2), vec3(.012,.13,.06), mid), vec3(1.,.33,.04), tip);
  gl_FragColor = vec4(c, (mix(.36, .82, mid * mid) + tip * .3) * smoothstep(${(TOP + .06).toFixed(2)}, ${(TOP - .25).toFixed(2)}, vY));${END}}`
const dark = `uniform float uDraw; varying float vT; void main(){ if (vT > uDraw) discard; gl_FragColor = vec4(.004,.02,.01, 1.);${END}}`

function strips(count, half) {
  const g = new THREE.BufferGeometry(), a = [], idx = []
  for (let n = 0; n < count; n++) for (let q = 0; q < Q; q++) for (const s of [-1, 1]) {
    const i = a.length / 3
    a.push(q / (Q - 1), count > 1 ? n / (count - 1) : .5, s * half)
    if (q && s === 1) idx.push(i - 3, i - 2, i - 1, i - 1, i - 2, i)
  }
  g.setAttribute('aA', new THREE.Float32BufferAttribute(a, 3)); g.setAttribute('position', g.getAttribute('aA')); g.setIndex(idx)
  for (const k of ['aFrom', 'aTo']) g.setAttribute(k, new THREE.Float32BufferAttribute(new Float32Array(a.length / 3 * 2), 2))
  return g
}
/** Start from whatever is on screen now and move to the new heights. */
function aim(g, rows, y, zs, mix) {
  const from = g.attributes.aFrom, to = g.attributes.aTo
  for (let i = 0; i < from.array.length; i++) from.array[i] += (to.array[i] - from.array[i]) * mix
  rows.forEach((r, n) => r.forEach((v, q) => { for (const s of [0, 1]) { const i = (n * Q + q) * 2 + s; to.array[2 * i] = y(v); to.array[2 * i + 1] = zs(n) } }))
  from.needsUpdate = to.needsUpdate = true
}
const ease = t => 1 - (1 - t) ** 3

function World({ s, still, stop, drag, places, labels, fresh }) {
  const { camera, size, invalidate } = useThree(), plane = useRef(null), v = useMemo(() => new THREE.Vector3(), []), t = useRef({ mix: 1, draw: 0, stop })
  const u = useMemo(() => ({ uMix: { value: 1 }, uDraw: { value: 0 } }), [])
  const g = useMemo(() => strips(s.rows.length, .017), [s.rows.length]), one = useMemo(() => strips(1, .034), [])
  useEffect(() => () => g.dispose(), [g])
  useLayoutEffect(() => { t.current.draw = still ? 1 : 0; t.current.first = true }, [fresh, still])
  useLayoutEffect(() => {
    const m = t.current.first ? 1 : u.uMix.value
    aim(g, s.rows, s.y, n => -DEEP + 2 * DEEP * n / (s.rows.length - 1), m)
    if (s.tv) aim(one, [s.tv], s.y, () => -DEEP + 2 * DEEP * s.rank, m)
    t.current.mix = still || t.current.first ? 1 : 0; t.current.first = false; u.uMix.value = ease(t.current.mix); invalidate()
  }, [s, g])
  useEffect(() => { invalidate() }, [stop, size, invalidate])
  useFrame((_, raw) => {
    const dt = Math.min(raw, .05), a = t.current
    a.mix = Math.min(1, a.mix + dt / .7); a.draw = Math.min(1, a.draw + dt / 1.5); u.uMix.value = ease(a.mix); u.uDraw.value = still ? 1 : a.draw * a.draw * (3 - 2 * a.draw)
    a.stop = still ? stop : a.stop + (stop - a.stop) * (1 - Math.exp(-dt * 8)); plane.current.position.x = a.stop; plane.current.visible = stop > 0
    const d = drag.current; d.yaw += (d.to - d.yaw) * (still ? 1 : 1 - Math.exp(-dt * 10))
    const ar = size.width / size.height, w = Math.sin(d.yaw), c = Math.cos(d.yaw), far = Math.max(13.6, 24.5 / ar) * (1 + .5 * Math.max(0, Math.abs(w) - .3))      // step back while turned
    camera.position.set(5 + far * w * .97, 2 + far * .24, far * c * .97); camera.lookAt(4.9, 1.75, 0); camera.updateMatrixWorld()
    places.forEach((p, i) => {
      const e = labels.current[i]; if (!e) return
      v.set(...(p.stop ? [a.stop, TOP + .22, 0] : p.at)).project(camera)
      e.style.transform = `translate(${((v.x + 1) / 2 * size.width).toFixed(1)}px,${((1 - v.y) / 2 * size.height).toFixed(1)}px)`
    })
    if (a.mix < 1 || a.draw < 1 && !still || Math.abs(a.stop - stop) > .004 || Math.abs(d.yaw - d.to) > .0005) invalidate()
  })
  const grid = useMemo(() => {
    const p = []
    for (const [val] of s.ax.ticks) p.push(0, s.y(val), -DEEP, 10, s.y(val), -DEEP)
    for (let x = 0; x <= 10; x++) p.push(x, 0, -DEEP, x, 0, DEEP)
    p.push(0, 0, DEEP, 10, 0, DEEP)
    return new Float32Array(p)
  }, [s])
  return <>
    <lineSegments key={grid.length + ':' + s.ax.hi}><bufferGeometry><bufferAttribute attach="attributes-position" args={[grid, 3]} /></bufferGeometry><lineBasicMaterial color="#10261a" transparent opacity={.2} /></lineSegments>
    <mesh geometry={g} frustumCulled={false} renderOrder={2}><shaderMaterial args={[{ uniforms: u, vertexShader: vertex, fragmentShader: ribbon, side: THREE.DoubleSide, transparent: true, depthWrite: false }]} /></mesh>
    {s.tv && <mesh geometry={one} frustumCulled={false} renderOrder={4}><shaderMaterial args={[{ uniforms: u, vertexShader: vertex, fragmentShader: dark, side: THREE.DoubleSide, transparent: true, depthTest: false }]} /></mesh>}
    <mesh ref={plane} position={[stop, TOP / 2, 0]} rotation-y={Math.PI / 2} renderOrder={3}><planeGeometry args={[2 * DEEP, TOP]} /><meshBasicMaterial color="#ff7a1a" transparent opacity={.2} side={THREE.DoubleSide} depthWrite={false} /></mesh>
  </>
}

/** All 200 futures as ribbons, side by side from the highest ten-year total (back) to the lowest (front). */
export default function FuturesScene({ s, D, mode, label, fresh, onLost }) {
  const [still] = useState(() => matchMedia('(prefers-reduced-motion:reduce)').matches), labels = useRef([]), kick = useRef(null)
  const drag = useRef({ yaw: -.3, to: -.3, x: null }), cum = mode === 'cumulative'
  const places = useMemo(() => [
    ...s.ax.ticks.map(([val, text]) => ({ text, at: [-.32, s.y(val), -DEEP] })),
    ...[0, 2, 4, 6, 8, 10].map(x => ({ text: x ? String(x) : 'Year 0', at: [x, -.32, DEEP + .1] })),
    { text: 'Measuring stops', stop: true, cls: 'pill', hide: !D.years },
    { text: `${fmt(D.total[0])} to ${fmt(D.total[4])}`, cls: 'pill end', hide: !cum, at: [10.1, s.y(Math.min(D.total[2], s.ax.hi)), 0] },
  ], [s, D, cum])
  const down = e => { drag.current.x = e.clientX; e.currentTarget.setPointerCapture(e.pointerId) }
  const move = e => { const d = drag.current; if (d.x === null) return; d.to = Math.min(.75, Math.max(-.75, d.to - (e.clientX - d.x) * .005)); d.x = e.clientX; kick.current?.() }
  const up = () => { drag.current.x = null }
  return <div className="fan3d" role="img" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
    aria-label={`${label} in 3D: ${D.paths.length} possible futures over ten years, using ${D.years} years of measurements. After ten years 90% of them lie between ${fmt(D.total[0])} and ${fmt(D.total[4])} tonnes of CO2 per hectare. The exact chart has every value.`}>
    <Canvas dpr={[1, 1.75]} frameloop="demand" camera={{ fov: 30, near: .1, far: 80 }} gl={{ antialias: true, alpha: true }} flat
      onCreated={x => { kick.current = x.invalidate; x.gl.domElement.addEventListener('webglcontextlost', () => { if (x.gl.domElement.isConnected) onLost() }) }}>
      <World {...{ s, still, stop: D.years, drag, places, labels, fresh }} />
    </Canvas>
    {places.map((p, i) => <span key={i} ref={e => { labels.current[i] = e }} className={p.cls} hidden={p.hide}><b>{p.text}</b></span>)}
  </div>
}
