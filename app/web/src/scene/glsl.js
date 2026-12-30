import { Color, Vector3 } from 'three'

export const SUN = new Vector3(.42, .2, -1).normalize()
const c = h => { const k = new Color(h); return `vec3(${k.r.toFixed(4)},${k.g.toFixed(4)},${k.b.toFixed(4)})` }

// One haze for sky, crops and soil, so the field melts into the horizon
export const AIR = /* glsl */`
const vec3 SUN = vec3(${SUN.toArray().map(v => v.toFixed(4)).join(',')});
float hash(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }
vec3 haze(vec3 dir){
  float s = max(dot(normalize(dir.xz), normalize(SUN.xz)), 0.);
  return mix(${c('#2f5d2b')}, ${c('#f2c063')}, pow(s, 7.) * .85);
}
vec3 air(vec3 col, vec3 dir, float d){ return mix(col, haze(dir), 1. - exp(-pow(d * .0165, 1.7))); }
`
// The drone's soft shadow, and the strip that already has rock on it
export const DRONE = /* glsl */`
uniform vec3 uDrone;
float shade(vec3 p){ vec2 q = (p.xz - uDrone.xz - vec2(-.6, 1.2)) / vec2(3.2, 1.9); return 1. - .55 * exp(-dot(q, q) * 1.6); }
float rocked(vec3 p){ return smoothstep(4.3, 3.1, abs(p.x - uDrone.x) + noise(p.xz * 1.7) * .9) * smoothstep(-.5, 3., p.z - uDrone.z); }
`
export const END = /* glsl */`
#include <tonemapping_fragment>
#include <colorspace_fragment>
`
