import { useMemo } from 'react'
import * as THREE from 'three'
import { AIR, DRONE, END } from './glsl.js'

const ROW = 1.35, NEAR = 15

/** One crop plant: arching leaves around a stem. `along` runs 0 to 1 from stem to tip. */
export function plant(leaves, segments, seed) {
  const pos = [], nor = [], along = [], idx = []
  let r = seed
  const rnd = () => (r = (r * 16807) % 2147483647) / 2147483647
  for (let l = 0; l < leaves; l++) {
    const a = l * 2.399 + rnd() * .5, tier = l / leaves, len = .72 - tier * .3 + rnd() * .12, rise = .35 + tier * .75, w = .17 - tier * .04
    const cx = Math.cos(a), cz = Math.sin(a), base = pos.length / 3
    for (let s = 0; s <= segments; s++) {
      const t = s / segments, out = len * t, y = .08 + tier * .3 + rise * t * .75 - t * t * (.62 - tier * .1)
      const half = w * Math.sin(Math.PI * Math.min(1, .12 + t * .88)) ** .8
      for (const side of [-1, 0, 1]) {
        pos.push(cx * out - cz * side * half, y + Math.abs(side) * half * .45, cz * out + cx * side * half)
        const slope = rise * .75 - 2 * t * (.62 - tier * .1)
        const n = new THREE.Vector3(-cx * slope + cz * side * .5, 1, -cz * slope - cx * side * .5).normalize()
        nor.push(n.x, n.y, n.z); along.push(t)
      }
      if (s) for (const k of [0, 1]) { const p = base + (s - 1) * 3 + k, q = p + 3; idx.push(p, q, p + 1, p + 1, q, q + 1) }
    }
  }
  const g = new THREE.InstancedBufferGeometry()
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3))
  g.setAttribute('along', new THREE.Float32BufferAttribute(along, 1))
  g.setIndex(idx)
  return g
}

const vertex = /* glsl */`
attribute vec4 aAt; attribute float along; attribute float aRnd;
uniform float uTime, uScroll, uLen, uNear;
varying vec3 vP, vN; varying float vT, vR;
void main(){
  float z = mod(aAt.y + uScroll, uLen) - uLen + uNear;
  float c = cos(aAt.z), s = sin(aAt.z);
  vec3 p = position * aAt.w; p.xz = mat2(c, s, -s, c) * p.xz;
  vN = normal; vN.xz = mat2(c, s, -s, c) * vN.xz;
  float gust = sin(uTime * 1.1 + aAt.x * .35 + z * .22) + .5 * sin(uTime * 2.3 + aAt.x * 1.1 + aRnd * 6.);
  p.x += gust * .045 * along; p.y -= abs(gust) * .02 * along;
  vP = p + vec3(aAt.x, 0., z); vT = along; vR = aRnd;
  gl_Position = projectionMatrix * viewMatrix * vec4(vP, 1.);
}`
const fragment = /* glsl */`
varying vec3 vP, vN; varying float vT, vR;
${AIR}${DRONE}
void main(){
  vec3 to = vP - cameraPosition; float d = length(to); vec3 v = to / d;
  vec3 n = normalize(vN) * (gl_FrontFacing ? 1. : -1.);
  float up = smoothstep(.05, .75, vP.y);
  vec3 leaf = mix(vec3(.012,.055,.012), vec3(.085,.27,.03), up * .75 + vT * .25);
  leaf *= .75 + .5 * vR; leaf = mix(leaf, vec3(.2,.32,.03), .25 * noise(vP.xz * .12));
  float lit = .4 + .75 * max(dot(n, SUN), 0.);
  float through = pow(max(dot(v, SUN), 0.), 3.) * up;                 // low sun shining through the leaves
  vec3 col = leaf * lit + vec3(.42,.5,.06) * through * .5 * (.4 + vT);
  col += vec3(1.,.8,.4) * pow(max(dot(reflect(v, n), SUN), 0.), 22.) * .16;
  col *= shade(vP);
  float dust = rocked(vP) * max(n.y, 0.) * (.25 + .5 * noise(vP.xz * 9.));
  col = mix(col, vec3(.2,.2,.18), dust * .55);
  gl_FragColor = vec4(air(col, v, d), 1.);
  ${END}
}`

const soilVertex = `varying vec3 vP; void main(){ vP = (modelMatrix * vec4(position,1.)).xyz; gl_Position = projectionMatrix * viewMatrix * vec4(vP,1.); }`
const soilFragment = /* glsl */`
varying vec3 vP; uniform float uScroll;
${AIR}${DRONE}
void main(){
  vec3 to = vP - cameraPosition; float d = length(to); vec2 g = vec2(vP.x, vP.z - uScroll);
  float furrow = .5 + .5 * cos(6.28318 * vP.x / ${ROW.toFixed(2)});
  vec3 col = mix(vec3(.055,.032,.016), vec3(.02,.02,.008), furrow) * (.7 + .6 * noise(g * 7.));
  float grit = step(.62, noise(g * 16.)) * rocked(vP);
  col = mix(col, vec3(.21,.215,.2) * (.6 + .7 * hash(floor(g * 16.))), grit * .85);
  gl_FragColor = vec4(air(col * shade(vP), to / d, d), 1.);
  ${END}
}`

function Plants({ geometry, from, to, half, step, shared }) {
  const g = useMemo(() => {
    const rows = Math.floor(half / ROW), len = to - from, per = Math.floor(len / step), at = [], rnd = []
    for (let i = -rows; i <= rows; i++) for (let k = 0; k < per; k++) {
      at.push((i + .5) * ROW + (Math.random() - .5) * .16, (k + Math.random() * .4) * step, Math.random() * 6.283, .85 + Math.random() * .45)
      rnd.push(Math.random())
    }
    geometry.setAttribute('aAt', new THREE.InstancedBufferAttribute(new Float32Array(at), 4))
    geometry.setAttribute('aRnd', new THREE.InstancedBufferAttribute(new Float32Array(rnd), 1))
    geometry.instanceCount = rnd.length
    return geometry
  }, [geometry, from, to, half, step])
  const uniforms = useMemo(() => ({ ...shared, uLen: { value: Math.floor((to - from) / step) * step }, uNear: { value: to } }), [shared, from, to, step])
  return <mesh geometry={g} frustumCulled={false}><shaderMaterial args={[{ vertexShader: vertex, fragmentShader: fragment, uniforms, side: THREE.DoubleSide }]} /></mesh>
}

export default function Field({ shared, light }) {
  const near = useMemo(() => plant(light ? 8 : 11, 5, 7), [light]), far = useMemo(() => plant(5, 2, 11), [])
  return <>
    <Plants geometry={near} from={-22} to={NEAR} half={light ? 16 : 27} step={.62} shared={shared} />
    <Plants geometry={far} from={light ? -70 : -105} to={-22} half={light ? 45 : 92} step={light ? 1.1 : .8} shared={shared} />
    <mesh rotation-x={-Math.PI / 2} position={[0, 0, -60]}><planeGeometry args={[320, 160]} />
      <shaderMaterial args={[{ vertexShader: soilVertex, fragmentShader: soilFragment, uniforms: shared }]} /></mesh>
  </>
}

const skyFragment = /* glsl */`
varying vec3 vP;
${AIR}
void main(){
  vec3 v = normalize(vP - cameraPosition);
  float a = atan(v.x, -v.z), trees = .012 + .02 * noise(vec2(a * 14., 1.)) + .008 * noise(vec2(a * 90., 5.));
  vec3 low = haze(v), col = mix(low, vec3(.012,.05,.03), smoothstep(0., .42, v.y));
  float s = max(dot(v, SUN), 0.);
  col += (vec3(1.,.62,.2) * pow(s, 60.) * .55 + vec3(.9,.6,.2) * pow(s, 9.) * .22) * smoothstep(-.045, .05, v.y);
  col = mix(col, low * vec3(.34,.42,.32), smoothstep(trees, trees - .004, v.y) * smoothstep(-.012, .014, v.y) * .7);
  gl_FragColor = vec4(col, 1.);
  ${END}
}`
export function Sky() {
  return <mesh frustumCulled={false}><sphereGeometry args={[180, 32, 24]} />
    <shaderMaterial args={[{ vertexShader: soilVertex, fragmentShader: skyFragment, side: THREE.BackSide, depthWrite: false }]} /></mesh>
}
