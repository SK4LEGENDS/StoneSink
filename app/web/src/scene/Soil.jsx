import { useMemo } from 'react'
import * as THREE from 'three'
import { plant } from './Field.jsx'

export const W = 3, D = 2, H = 4               // half width, half depth and height of the soil block
/** Every uniform the block uses, with the values that leave it unchanged. */
export const soilUniforms = (over = {}) => Object.fromEntries(Object.entries({ uTime: 0, uFall: 0, uMix: 0, uRain: 0, uGas: 0, uWet: 0, uBind: 0, uPour: 0, uDraw: 0, uYears: 1, uDose: 1, uGrain: 1, uWarm: .5, uSpin: 0, uAround: 0, ...over }).map(([k, value]) => [k, { value }]))
const LIGHT = /* glsl */`
uniform float uSpin;
const vec3 SUN = normalize(vec3(.55, .75, .5));
float hash(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }
// the sun stays put while the block turns
vec3 lit(vec3 c, vec3 n){ float a = cos(uSpin), b = sin(uSpin); vec3 s = vec3(a * SUN.x - b * SUN.z, SUN.y, b * SUN.x + a * SUN.z); return c * (.42 + .2 * n.y + .95 * max(dot(n, s), 0.)); }
`
const PLAIN = `varying vec3 vP, vN; void main(){ vP = position; vN = normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }`
export const OUT = '\n#include <colorspace_fragment>\n'            // three only expands an include on its own line

// Deep soil is pale, topsoil is dark
const EARTH = /* glsl */`vec3 earth(float y, float n){ float d = -y + n * .35;
  vec3 c = mix(vec3(.05,.028,.014), vec3(.15,.082,.036), smoothstep(.35, 1.1, d));
  c = mix(c, vec3(.26,.155,.07), smoothstep(1.5, 2.3, d)); return mix(c, vec3(.3,.26,.2), smoothstep(3.2, 3.6, d)); }`

const instanced = (base, attrs, count) => {
  const g = new THREE.InstancedBufferGeometry()
  g.index = base.index; for (const k in base.attributes) g.setAttribute(k, base.attributes[k])
  for (const [k, size, data] of attrs) g.setAttribute(k, new THREE.InstancedBufferAttribute(new Float32Array(data), size))
  g.instanceCount = count
  return g
}
const make = (n, f) => { const out = []; for (let i = 0; i < n; i++) out.push(...f(i)); return out }
const R = (a = 0, b = 1) => a + Math.random() * (b - a)

function stone() {                             // a rough pebble
  const g = new THREE.IcosahedronGeometry(1, 1), p = g.attributes.position, v = new THREE.Vector3()
  for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); v.multiplyScalar(.82 + .3 * Math.abs(Math.sin(v.x * 5 + v.y * 9 + v.z * 7))); p.setXYZ(i, v.x, v.y, v.z) }
  g.computeVertexNormals()
  return g
}

const stoneVertex = /* glsl */`
attribute vec3 aAt; attribute vec4 aR; attribute float aKind; uniform float uFall, uMix, uDose, uGrain, uAround;
varying vec3 vP, vN, vW; varying float vR, vK;
mat3 turn(vec3 a){ vec3 s = sin(a), c = cos(a); return mat3(c.y*c.z, c.y*s.z, -s.y, s.x*s.y*c.z-c.x*s.z, s.x*s.y*s.z+c.x*c.z, s.x*c.y, c.x*s.y*c.z+s.x*s.z, c.x*s.y*s.z-s.x*c.z, c.x*c.y); }
void main(){
  float f = clamp(uFall * 1.7 - aR.w * .7, 0., 1.), drop = 1. - f * f;     // spread rock falls, mixed rock appears later
  float size = aR.x * (aKind < .5 ? 1. : aKind < 1.5 ? smoothstep(0., .04, f) : smoothstep(aR.w * .7, aR.w * .7 + .3, uMix));
  if (aKind > .5) size *= uGrain * smoothstep(0., .05, uDose * 1.05 - fract(aR.y * 7.13 + aR.z * 3.71));      // rock dose and grain size
  mat3 m = turn(vec3(aR.y, aR.z, aR.w) * 6.28 + (aKind == 1. ? drop * 9. : 0.));
  vec3 p = m * (position * vec3(1., .78, .9)) * size + aAt; if (uAround > .5 && aKind != 1. && fract(aR.z * 17.3) < .5) p.xz *= -1.;   // cover all four sides
  if (aKind == 1.) p.y += drop * 7.;
  vP = aAt; vW = p;  vN = m * normal; vR = aR.z; vK = aKind; gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.);
}`
const stoneFragment = /* glsl */`
varying vec3 vP, vN, vW; varying float vR, vK; ${LIGHT}${EARTH}
void main(){ vec3 n = normalize(cross(dFdx(vW), dFdy(vW))); n = normalize(mix(n, normalize(vN), .45));
  vec3 c = vK < .5 ? earth(vP.y, vR) * (.75 + 1.1 * vR) : mix(vec3(.055,.062,.066), vec3(.2,.22,.225), vR) * (.85 + .3 * noise(vW.xy * 40.));
  gl_FragColor = vec4(lit(c, n) * 1.5, 1.); ${OUT} }`

export default function Soil({ u, light }) {
  const g = useMemo(() => {
    const face = (y0, y1) => Math.random() < .62 ? [R(-W, W), R(y0, y1), D] : [W, R(y0, y1), R(-D, D)]
    const twice = u.uAround.value ? 2 : 1, n = (light ? 1500 : 2600) * twice, top = light ? 900 : 1700, mixed = (light ? 130 : 210) * twice
    const at = [], r = [], kind = []
    for (let i = 0; i < n; i++) { const p = face(-H, -.05); at.push(...p); r.push(R(.035, .06) + Math.random() ** 5 * .16 * (p[1] < -1 ? 1.2 : .7), R(), R(), R()); kind.push(0) }
    for (let i = 0; i < top; i++) { at.push(R(-W, W), R(.02, .07), R(-D, D)); r.push(R(.028, .062), R(), R(), R()); kind.push(1) }
    for (let i = 0; i < mixed; i++) { const y = -(Math.random() ** 1.4) * 1.5 - .08, p = face(y, y); if (p[2] === D) p[2] += .04; else p[0] += .04; at.push(...p); r.push(R(.06, .15), R(), R(), R()); kind.push(2) }
    const crop = [], cr = []
    for (let i = 0; i < 6; i++) for (let k = 0; k < 9; k++) { crop.push(-2.5 + i, 0, -1.72 + k * .43 + R(-.05, .05)); cr.push(R(0, 6.28), R(.5, .72), R()) }
    return {
      stones: instanced(stone(), [['aAt', 3, at], ['aR', 4, r], ['aKind', 1, kind]], kind.length),
      crops: instanced(plant(light ? 7 : 10, 5, 7), [['aAt', 3, crop], ['aR', 3, cr]], cr.length / 3),
      block: new THREE.BoxGeometry(W * 2, H, D * 2, 1, 1, 1).translate(0, -H / 2, 0),
    }
  }, [light])
  return <>
    <mesh geometry={g.block}><shaderMaterial args={[{ uniforms: u, vertexShader: PLAIN, fragmentShader: `varying vec3 vP, vN; ${LIGHT}${EARTH}
      void main(){ vec2 q = abs(vN.x) > .5 ? vP.zy : abs(vN.y) > .5 ? vP.xz : vP.xy; float n = noise(q * 9.) * .6 + noise(q * 28.) * .4;
      gl_FragColor = vec4(lit(earth(vP.y, noise(q * 2.)) * (.5 + .8 * n), vN) * 1.35, 1.); ${OUT} }` }]} /></mesh>
    <mesh geometry={g.stones} frustumCulled={false}><shaderMaterial args={[{ vertexShader: stoneVertex, fragmentShader: stoneFragment, uniforms: u }]} /></mesh>
    <mesh geometry={g.crops} frustumCulled={false}><shaderMaterial args={[{ uniforms: u, side: THREE.DoubleSide,
      vertexShader: `attribute vec3 aAt, aR; attribute float along; uniform float uTime; varying vec3 vN; varying float vT, vY;
        void main(){ float c = cos(aR.x), s = sin(aR.x); vec3 p = position * aR.y; p.xz = mat2(c, s, -s, c) * p.xz; vN = normal; vN.xz = mat2(c, s, -s, c) * vN.xz;
        p.x += sin(uTime * 1.3 + aAt.x + aAt.z) * .025 * along; vT = along; vY = position.y; gl_Position = projectionMatrix * modelViewMatrix * vec4(p + aAt, 1.); }`,
      fragmentShader: `uniform float uWarm; varying vec3 vN; varying float vT, vY; ${LIGHT}
        void main(){ vec3 n = normalize(vN) * (gl_FrontFacing ? 1. : -1.); vec3 c = mix(vec3(.015,.1,.02), vec3(.13,.42,.05), smoothstep(.05, .8, vY) * .7 + vT * .3);
        c = mix(c, vec3(.62,.74,.78), smoothstep(.3, .06, uWarm) * (.15 + .6 * vT)); c = mix(c, vec3(.34,.36,.04), smoothstep(.6, 1., uWarm) * .45);     // frost when cold, yellowing when hot
        gl_FragColor = vec4(lit(c, n) * 1.35 + vec3(.1,.14,.01) * vT * .4, 1.); ${OUT} }` }]} /></mesh>
  </>
}

/** Rain, CO2 molecules and the water that carries carbon down. Orange always means carbon. */
export function Flow({ u, light, gas = true }) {
  const g = useMemo(() => {
    const rain = light ? 260 : 520, mol = 46, drops = light ? 260 : 440
    const ball = (x, r, c) => { const s = new THREE.SphereGeometry(r, 18, 14).translate(x, 0, 0); s.setAttribute('color', new THREE.Float32BufferAttribute(make(s.attributes.position.count, () => c), 3)); return s }
    const parts = [ball(0, .062, [1, .33, .03]), ball(-.095, .052, [.8, .84, .8]), ball(.095, .052, [.8, .84, .8])], m = new THREE.BufferGeometry()
    for (const k of ['position', 'normal', 'color']) m.setAttribute(k, new THREE.Float32BufferAttribute(parts.flatMap(p => [...p.attributes[k].array]), 3))
    let o = 0; m.setIndex(parts.flatMap(p => { const i = [...p.index.array].map(v => v + o); o += p.attributes.position.count; return i }))
    return {
      rain: instanced(new THREE.BoxGeometry(.012, .34, .012), [['aR', 4, make(rain, () => [R(-W, W), R(-D, D), R(), R()])]], rain),
      mol: instanced(m, [['aR', 4, make(mol, () => [R(-2.7, 2.8), R(), R(), R()])]], mol),
      drops: instanced(new THREE.SphereGeometry(1, 14, 10), [['aR', 4, make(drops, () => [R(-1, 1), R(), R(), R()])]], drops),
    }
  }, [light])
  return <>
    <mesh geometry={g.rain} frustumCulled={false} renderOrder={3}><shaderMaterial args={[{ uniforms: u, transparent: true, depthWrite: false,
      vertexShader: `attribute vec4 aR; uniform float uTime, uRain; varying float vA; void main(){ float f = fract(uTime * (.75 + .3 * aR.w) + aR.z); vA = step(aR.w, uRain) * smoothstep(0., .15, f);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position + vec3(aR.x, mix(5.2, .1, f), aR.y), 1.); }`,
      fragmentShader: `varying float vA; void main(){ if (vA < .01) discard; gl_FragColor = vec4(.17,.4,.62, vA * .7); ${OUT} }` }]} /></mesh>
    {gas && <mesh geometry={g.mol} frustumCulled={false}><shaderMaterial args={[{ uniforms: u, vertexColors: true,
      vertexShader: `attribute vec4 aR; uniform float uTime, uGas; varying vec3 vN, vC; void main(){ float f = fract(uTime * (.055 + .03 * aR.w) + aR.y), a = uTime * .8 * (aR.z - .5) + aR.z * 6.28;
        float y = mix(2.6, -.25 - aR.w * 1.1, f), show = step(aR.y * .999, uGas) * smoothstep(0., .08, f) * smoothstep(1., .93, f);
        mat3 m = mat3(cos(a), sin(a), 0., -sin(a), cos(a), 0., 0., 0., 1.); vec3 p = m * position * show * 1.15;
        vN = m * normal; vC = color; p += vec3(aR.x + sin(uTime * .5 + aR.z * 20.) * .16, y, ${(D + .2).toFixed(2)} + .12 * aR.z); gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.); }`,
      fragmentShader: `varying vec3 vN, vC; ${LIGHT} void main(){ gl_FragColor = vec4(lit(vC, normalize(vN)) * 1.05, 1.); ${OUT} }` }]} /></mesh>}
    <mesh geometry={g.drops} frustumCulled={false} renderOrder={2}><shaderMaterial args={[{ uniforms: u, transparent: true,
      vertexShader: `attribute vec4 aR; uniform float uTime, uWet, uBind, uAround; varying vec3 vN, vV; varying float vC; void main(){ float f = fract(uTime * (.045 + .03 * aR.w) + aR.y), y = -.02 - f * 3.75;
        float wig = sin(y * 5. + aR.z * 40.) * .09 + sin(y * 11. + aR.w * 30.) * .05, side = step(.68, aR.z);
        vec3 at = side < .5 ? vec3(aR.x * 2.9 + wig, y, ${(D + .13).toFixed(2)}) : vec3(${(W + .13).toFixed(2)}, y, aR.x * 1.9 + wig);
        at.x = mix(at.x, 1.9, (1. - side) * smoothstep(-2.9, -3.75, y) * .85 * (1. - uAround)); if (uAround > .5 && fract(aR.y * 13.7) < .5) at.xz *= -1.;                    // the gravel leads to the pipe
        vC = step(aR.w, .72) * uBind * smoothstep(-.55, -1.15, y + aR.z * .3); float s = step(aR.z * .3 + aR.w * .7, uWet) * smoothstep(0., .05, f) * smoothstep(1., .96, f) * (.045 + .035 * aR.w);
        vec4 v = modelViewMatrix * vec4(position * vec3(1., 1.18, 1.) * s + at, 1.); vN = normalMatrix * normal; vV = -normalize(v.xyz); gl_Position = projectionMatrix * v; }`,
      fragmentShader: `varying vec3 vN, vV; varying float vC; void main(){ float k = max(dot(normalize(vN), vV), 0.); vec3 w = mix(vec3(.5,.8,.98), vec3(.05,.3,.6), k) ; w = mix(w, vec3(1.,.27,.02), vC * smoothstep(.72, .8, k));
        w += pow(max(dot(normalize(vN), normalize(vec3(.4,.8,.5))), 0.), 30.) * .8; gl_FragColor = vec4(w, mix(.95, .82, k * (1. - vC))); ${OUT} }` }]} /></mesh>
  </>
}

const PIPE = [1.9, -3.72, D]
export const BOTTLE = [1.9, -5.15, D + .92]
export function Drain({ u, water }) {
  const g = useMemo(() => {
    const v = (x, y) => new THREE.Vector2(x, y), body = [v(0, 0), v(.3, 0), v(.34, .04), v(.34, .62), v(.3, .74), v(.15, .86), v(.15, 1), v(.18, 1), v(.18, 1.05), v(.13, 1.05)]
    return { glass: new THREE.LatheGeometry(body, 40), water: new THREE.CylinderGeometry(.31, .31, .62, 32).translate(0, .31, 0) }
  }, [])
  return <>
    <mesh position={[PIPE[0], PIPE[1], PIPE[2] + .42]} rotation-x={Math.PI / 2 + .06}><cylinderGeometry args={[.15, .15, 1, 28, 1, true]} /><meshStandardMaterial color="#e9ece6" roughness={.45} side={THREE.DoubleSide} /></mesh>
    <mesh position={[BOTTLE[0], -4.4, BOTTLE[2] - .02]}><cylinderGeometry args={[.035, .022, 1.28, 12, 1]} /><shaderMaterial args={[{ uniforms: u, transparent: true,
      vertexShader: `varying vec2 vU; uniform float uTime, uPour; void main(){ vU = uv; vec3 p = position; p.xz *= 1. + .25 * sin(p.y * 16. + uTime * 14.); gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.); }`,
      fragmentShader: `varying vec2 vU; uniform float uTime, uPour; void main(){ if (1. - vU.y > uPour * 1.05 || uPour < .02) discard; float c = step(.8, fract(vU.y * 5. + uTime * 2.2)); gl_FragColor = vec4(mix(vec3(.12,.42,.7), vec3(1.,.3,.03), c), .9); ${OUT} }` }]} /></mesh>
    <group position={BOTTLE}>
      <mesh geometry={g.water} ref={water} position={[0, .03, 0]} scale={[1, .001, 1]}><meshStandardMaterial color="#2f86c6" roughness={.2} transparent opacity={.85} /></mesh>
      <mesh geometry={g.glass} renderOrder={4}><meshPhysicalMaterial color="#dff0ea" roughness={.06} transparent opacity={.32} clearcoat={1} side={THREE.DoubleSide} depthWrite={false} /></mesh>
      <mesh position={[0, .34, 0]} renderOrder={5}><cylinderGeometry args={[.347, .347, .26, 32, 1, true, -.7, 1.4]} /><meshStandardMaterial color="#fbfbf6" roughness={.8} /></mesh>
    </group>
    <mesh position={[0, -5.17, 0]} rotation-x={-Math.PI / 2}><planeGeometry args={[22, 18]} /><shaderMaterial args={[{ transparent: true, depthWrite: false,
      vertexShader: `varying vec2 vU; void main(){ vU = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }`,
      fragmentShader: `varying vec2 vU; void main(){ float a = exp(-pow(length(vU / vec2(4.2, 3.)), 2.6)) * .42 + exp(-pow(length((vU - vec2(1.9, -2.92)) / vec2(.55, .42)), 2.)) * .25; gl_FragColor = vec4(.12,.1,.05, a); ${OUT} }` }]} /></mesh>
  </>
}
