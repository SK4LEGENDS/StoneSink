import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'

const ARMS = [[-2.05, -.95], [2.05, -.95], [-2.35, .35], [2.35, .35], [-1.35, 1.45], [1.35, 1.45]]
export const NOZZLES = [-2.6, -1.3, 0, 1.3, 2.6]

function Rod({ from, to, r = .05, material }) {
  const { p, q, l } = useMemo(() => {
    const a = new THREE.Vector3(...from), b = new THREE.Vector3(...to), d = b.clone().sub(a)
    return { p: a.add(b).multiplyScalar(.5), l: d.length(), q: new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize()) }
  }, [])
  return <mesh position={p} quaternion={q} material={material}><cylinderGeometry args={[r, r, l, 10]} /></mesh>
}

export default function Drone({ motion }) {
  const props = useRef([])
  const g = useMemo(() => ({
    shell: new RoundedBoxGeometry(1.25, .5, 1.7, 6, .22), tank: new RoundedBoxGeometry(1.0, .62, 1.05, 6, .2), blade: new RoundedBoxGeometry(1.5, .02, .11, 2, .01),
  }), [])
  const m = useMemo(() => ({
    shell: new THREE.MeshPhysicalMaterial({ color: '#f1f4ec', roughness: .28, clearcoat: .8, clearcoatRoughness: .2 }),
    dark: new THREE.MeshStandardMaterial({ color: '#15191a', roughness: .45, metalness: .5 }),
    tank: new THREE.MeshPhysicalMaterial({ color: '#7fae3a', roughness: .35, clearcoat: .5 }),
    lens: new THREE.MeshPhysicalMaterial({ color: '#050808', roughness: .05, clearcoat: 1 }),
    lamp: new THREE.MeshBasicMaterial({ color: '#d6ff7a' }), red: new THREE.MeshBasicMaterial({ color: '#ff5a3c' }),
    blur: new THREE.MeshBasicMaterial({ color: '#fff3d6', transparent: true, opacity: .1, depthWrite: false, side: THREE.DoubleSide }),
    blade: new THREE.MeshStandardMaterial({ color: '#2a2f2e', roughness: .4, transparent: true, opacity: .55 }),
  }), [])
  useFrame((_, dt) => { if (motion.current) props.current.forEach((p, i) => { if (p) p.rotation.y += (i % 2 ? 1 : -1) * Math.min(dt, .05) * 38 }) })
  return <group>
    <mesh geometry={g.shell} material={m.shell} position={[0, .22, 0]} />
    <mesh material={m.dark} position={[0, .47, -.35]} scale={[.42, .1, .5]}><sphereGeometry args={[1, 24, 16]} /></mesh>
    <mesh geometry={g.tank} material={m.tank} position={[0, -.24, .1]} />
    <mesh material={m.dark} position={[0, -.02, 1.02]} rotation-x={Math.PI / 2}><cylinderGeometry args={[.19, .22, .26, 24]} /></mesh>
    <mesh material={m.lens} position={[0, -.02, 1.16]}><sphereGeometry args={[.14, 20, 14]} /></mesh>
    {[-.4, .4].map(x => <mesh key={x} material={m.lamp} position={[x, .24, .86]} scale={[.12, .035, .02]}><sphereGeometry args={[1, 12, 8]} /></mesh>)}
    {ARMS.map(([x, z], i) => <group key={i}>
      <Rod from={[Math.sign(x) * .45, .2, z * .35]} to={[x, .32, z]} r={.055} material={m.dark} />
      <mesh material={m.shell} position={[x, .36, z]}><cylinderGeometry args={[.12, .15, .26, 18]} /></mesh>
      <group position={[x, .52, z]} ref={e => { props.current[i] = e }} rotation-y={i * 1.1}><mesh geometry={g.blade} material={m.blade} /></group>
      <mesh material={m.blur} position={[x, .52, z]} rotation-x={-Math.PI / 2}><circleGeometry args={[.76, 40]} /></mesh>
      <mesh material={z < 0 ? m.red : m.lamp} position={[x, .2, z + .1]}><sphereGeometry args={[.035, 10, 8]} /></mesh>
    </group>)}
    <Rod from={[-2.75, -.42, .25]} to={[2.75, -.42, .25]} r={.03} material={m.dark} />
    {NOZZLES.map(x => <mesh key={x} material={m.dark} position={[x, -.5, .25]}><coneGeometry args={[.09, .18, 14]} /></mesh>)}
    {[-1, 1].map(s => <group key={s}>
      <Rod from={[s * .42, -.1, -.5]} to={[s * .72, -.95, -.6]} r={.032} material={m.dark} /><Rod from={[s * .42, -.1, .55]} to={[s * .72, -.95, .65]} r={.032} material={m.dark} />
      <Rod from={[s * .72, -.95, -.9]} to={[s * .72, -.95, .95]} r={.036} material={m.dark} /></group>)}
  </group>
}

const vertex = /* glsl */`
attribute vec4 aSeed; attribute float aNozzle; uniform float uTime, uPx; uniform vec3 uDrone;
varying float vA, vG;
void main(){
  float life = fract(uTime * (.42 + .16 * aSeed.w) + aSeed.x), a = aSeed.y * 6.2831, grain = step(.72, aSeed.z);
  float r = sqrt(aSeed.w) * mix(.95, .6, grain) * pow(life, .8);
  float h = uDrone.y - .55;
  vec3 p = uDrone + vec3(aNozzle, -.55, .25);
  p += vec3(cos(a) * r, -h * mix(life, life * (.55 + .45 * life), grain), sin(a) * r * .8 + life * life * mix(2.6, 1.1, grain));
  p.x += .12 * sin(uTime * 3. + aSeed.x * 30.) * life;
  vG = grain; vA = smoothstep(0., .05, life) * mix(pow(1. - life, .9) * .1, smoothstep(1., .92, life) * .9, grain);
  vec4 v = viewMatrix * vec4(p, 1.);
  gl_Position = projectionMatrix * v; gl_PointSize = uPx * mix(.3 + life * .95, .045 + .035 * aSeed.w, grain) / -v.z;
}`
const fragment = /* glsl */`
varying float vA, vG;
void main(){
  float d = length(gl_PointCoord - .5) * 2.; if (d > 1.) discard;
  vec3 col = mix(vec3(.78, .6, .36), mix(vec3(.16, .15, .12), vec3(.6, .52, .38), fract(vA * 7.)), vG);
  gl_FragColor = vec4(col, vA * mix(pow(1. - d, 2.), 1., vG));
  #include <colorspace_fragment>
}`

/** Crushed rock leaving the nozzles: lit dust plus heavier grains. */
export function RockSpray({ shared, count }) {
  const g = useMemo(() => {
    const seed = new Float32Array(count * 4).map(() => Math.random()), noz = new Float32Array(count).map((_, i) => NOZZLES[i % NOZZLES.length])
    const b = new THREE.BufferGeometry()
    b.setAttribute('position', new THREE.BufferAttribute(new Float32Array(count * 3), 3))
    b.setAttribute('aSeed', new THREE.BufferAttribute(seed, 4)); b.setAttribute('aNozzle', new THREE.BufferAttribute(noz, 1))
    return b
  }, [count])
  return <points geometry={g} frustumCulled={false}><shaderMaterial args={[{ vertexShader: vertex, fragmentShader: fragment, uniforms: shared, transparent: true, depthWrite: false }]} /></points>
}
