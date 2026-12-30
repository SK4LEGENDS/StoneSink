import { useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import Field, { Sky } from './Field.jsx'
import Drone, { RockSpray } from './Drone.jsx'
import { SUN } from './glsl.js'

const SPEED = 2.6, STILL = 6.5            // field speed in m/s; the moment shown when motion is off

function World({ moving, light, onReady }) {
  const { gl, scene, camera, size, setDpr } = useThree()
  const drone = useRef(null), motion = useRef(moving), pointer = useRef([0, 0]), look = useRef([0, 0]), clock = useRef(moving ? 0 : STILL), slow = useRef([0, 0])
  motion.current = moving
  const shared = useMemo(() => ({ uTime: { value: 0 }, uScroll: { value: 0 }, uPx: { value: 1 }, uDrone: { value: new THREE.Vector3() } }), [])
  useEffect(() => {
    const p = new THREE.PMREMGenerator(gl), env = p.fromScene(new RoomEnvironment(), .04)
    scene.environment = env.texture; scene.environmentIntensity = .35
    const move = e => { pointer.current = [e.clientX / innerWidth * 2 - 1, e.clientY / innerHeight * 2 - 1] }
    addEventListener('pointermove', move, { passive: true })
    return () => { removeEventListener('pointermove', move); env.dispose(); p.dispose() }
  }, [gl, scene])
  useFrame((_, raw) => {
    const dt = Math.min(raw, .05)
    if (moving) {
      clock.current += dt
      // two slow stretches in a row: draw fewer pixels
      const s = slow.current; if (raw < .25) { s[0]++; s[1] += raw }          // longer gaps mean a throttled tab, not a slow scene
      if (s[0] === 60) { if (s[1] / 60 > 1 / 36 && clock.current > 3) setDpr(d => Math.max(.75, (typeof d === 'number' ? d : 1) * .8)); slow.current = [0, 0] }
    }
    const t = clock.current, wide = size.width / size.height, tall = wide < .9
    const enter = 1 - (1 - Math.min(1, t / 2.6)) ** 4
    const x = (tall ? 0 : Math.min(4.3, 1.4 + wide * 1.55)) + Math.sin(t * .5) * .35, y = (tall ? 5.9 : 5.75) + Math.sin(t * 1.1) * .12, z = (tall ? wide < .6 ? -7.5 : -3 : -1.5) - (1 - enter) * 4
    shared.uTime.value = t; shared.uScroll.value = t * SPEED; shared.uDrone.value.set(x, y, z)
    shared.uPx.value = size.height * gl.getPixelRatio()
    drone.current.position.set(x, y, z)
    drone.current.rotation.set(-.1 + Math.sin(t * .9) * .015, Math.PI + -.16 + Math.sin(t * .4) * .05, -Math.cos(t * .5) * .05)
    const k = moving ? 1 - Math.exp(-dt * 3) : 1, to = moving ? pointer.current : [0, 0]
    look.current = look.current.map((v, i) => v + (to[i] - v) * k)
    const [mx, my] = look.current
    camera.position.set(mx * .9, (tall ? 7.2 : 6.3) + (1 - enter) * 3.5 - my * .35, tall ? 14.5 : 10.5)
    camera.lookAt(mx * .3, tall ? -.6 : 1.9, -12)
  })
  useEffect(() => { onReady() }, [])
  return <>
    <Sky /><Field shared={shared} light={light} />
    <directionalLight position={SUN.clone().multiplyScalar(20)} intensity={3.2} color="#ffd08a" />
    <directionalLight position={[-6, 9, 12]} intensity={1.7} color="#e9ffd8" />
    <group ref={drone}><Drone motion={motion} /></group>
    <RockSpray shared={shared} count={light ? 3500 : 9000} />
  </>
}

export default function HeroScene({ moving, onReady }) {
  const box = useRef(null), [seen, setSeen] = useState(true)
  const [light] = useState(() => matchMedia('(max-width:900px),(pointer:coarse)').matches || (navigator.hardwareConcurrency ?? 8) < 6)
  useEffect(() => {
    const o = new IntersectionObserver(([e]) => setSeen(e.isIntersecting))
    o.observe(box.current)
    return () => o.disconnect()
  }, [])
  return <div ref={box} className="scene">
    <Canvas dpr={[1, light ? 1.25 : 1.5]} frameloop={seen && moving ? 'always' : 'demand'} camera={{ fov: 42, near: .1, far: 220 }}
      gl={{ antialias: true, powerPreference: 'high-performance', toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 1.25 }}>
      <World moving={moving} light={light} onReady={onReady} />
    </Canvas>
  </div>
}
