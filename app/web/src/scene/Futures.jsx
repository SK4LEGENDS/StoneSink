import { useMemo } from 'react'
import * as THREE from 'three'
import { OUT } from './Soil.jsx'
import fan from '../futures.json'

export const FAN = { x: 4.6, y: -3.9, w: 8.4, h: .4 }        // where year 0 sits, width of ten years, height of 1 t CO2/ha
export const yearX = y => FAN.x + FAN.w * y / 10

/** The model's 200 futures after 1 to 5 measured years, as ribbons side by side. */
export default function Futures({ u }) {
  const g = useMemo(() => {
    const N = fan[0].length, Q = fan[0][0].length + 1, a = [], b = [], c = [], idx = []
    for (let n = 0; n < N; n++) for (let q = 0; q < Q; q++) for (const s of [-1, 1]) {
      const y = fan.map(f => q ? f[n][q - 1] : 0), i = a.length / 4
      a.push(q / (Q - 1), n / (N - 1), s, y[4]); b.push(...y.slice(0, 4)); c.push(0, 0, 0)
      if (q && s === 1) idx.push(i - 3, i - 2, i - 1, i - 1, i - 2, i)
    }
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.Float32BufferAttribute(c, 3)); g.setAttribute('aA', new THREE.Float32BufferAttribute(a, 4)); g.setAttribute('aY', new THREE.Float32BufferAttribute(b, 4)); g.setIndex(idx)
    return g
  }, [])
  const base = `gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.);`
  return <>
    <mesh geometry={g} frustumCulled={false}><shaderMaterial args={[{ uniforms: u, side: THREE.DoubleSide, transparent: true, depthWrite: false,
      vertexShader: `attribute vec4 aA, aY; uniform float uYears; varying float vT, vR; void main(){ float m = clamp(uYears - 1., 0., 4.);
        vec4 w = max(1. - abs(vec4(0.,1.,2.,3.) - m), 0.); float y = dot(aY, w) + aA.w * max(1. - abs(4. - m), 0.); vT = aA.x; vR = aA.y;
        vec3 p = vec3(${FAN.x.toFixed(2)} + ${FAN.w.toFixed(2)} * aA.x, ${FAN.y.toFixed(2)} + ${FAN.h.toFixed(2)} * y + aA.z * .017, 1.7 - 3.4 * aA.y); ${base} }`,
      fragmentShader: `uniform float uDraw, uYears; varying float vT, vR; void main(){ if (vT > uDraw || uDraw < .01) discard; float mid = 1. - abs(vR - .5) * 2., tip = smoothstep(.05, 0., uDraw - vT) * step(uDraw, .999);
        vec3 c = mix(vec3(.12,.42,.2), vec3(.012,.13,.06), mid); c = mix(c, vec3(1.,.33,.04), tip); gl_FragColor = vec4(c, mix(.34, .8, mid * mid) + tip * .4); ${OUT} }` }]} /></mesh>
    <mesh frustumCulled={false}><planeGeometry args={[1, 1]} /><shaderMaterial args={[{ uniforms: u, side: THREE.DoubleSide, transparent: true, depthWrite: false,
      vertexShader: `uniform float uYears; varying vec2 vU; void main(){ vU = uv; vec3 p = vec3(${FAN.x.toFixed(2)} + ${(FAN.w / 10).toFixed(3)} * uYears, ${FAN.y.toFixed(2)} + uv.y * 4.4, 1.9 - 3.8 * uv.x); ${base} }`,
      fragmentShader: `uniform float uDraw; varying vec2 vU; void main(){ if (uDraw < .5) discard; gl_FragColor = vec4(1.,.36,.05, .3 * (1. - vU.y * .8) * smoothstep(.5, 1., uDraw)); ${OUT} }` }]} /></mesh>
    <mesh position={[FAN.x + FAN.w / 2, FAN.y - .02, 0]} rotation-x={-Math.PI / 2}><planeGeometry args={[FAN.w, 3.8]} /><shaderMaterial args={[{ uniforms: u, transparent: true, depthWrite: false,
      vertexShader: `varying vec2 vU; void main(){ vU = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }`,
      fragmentShader: `uniform float uDraw; varying vec2 vU; void main(){ if (uDraw < .01) discard; float x = vU.x * 10., l = smoothstep(.03, .0, abs(x - floor(x + .5))); gl_FragColor = vec4(.04,.23,.13, (.07 + l * .3) * smoothstep(0., .3, uDraw) * step(vU.x, uDraw + .02)); ${OUT} }` }]} /></mesh>
  </>
}
