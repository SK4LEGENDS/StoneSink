import { lazy, Suspense, useState } from 'react'
import Quiet from './Quiet.jsx'

const FarmBlock = lazy(() => import('../scene/FarmBlock.jsx'))
export default function FarmStage({ farm }) {
  const [moving, setMoving] = useState(() => !matchMedia('(prefers-reduced-motion:reduce)').matches), [gone, setGone] = useState(false)
  if (gone) return null
  const t = Number(farm.temp), warm = String(farm.temp ?? '').trim() && Number.isFinite(t) ? Math.min(100, Math.max(0, t / 28 * 100)) : 50
  return <figure className="farm3d" style={{ '--warm': `${warm}%` }}>
    <Quiet onFail={() => setGone(true)} wait={<div className="turn" />}><Suspense fallback={<div className="turn" />}><FarmBlock farm={farm} moving={moving} /></Suspense></Quiet>
    <button type="button" className="hold" onClick={() => setMoving(!moving)}>{moving ? 'Pause' : 'Play'}</button>
    <figcaption>Change a number below and the block follows. The ring colour shows soil pH. Not to scale.</figcaption>
  </figure>
}
