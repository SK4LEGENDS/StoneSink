import { lazy, Suspense, useMemo } from 'react'
import Quiet from './Quiet.jsx'

const Scene = lazy(() => import('../scene/FuturesScene.jsx').then(m => ({ default: function Loaded(props) {
  const { years, used, mode, truth, fixed } = props
  const s = useMemo(() => m.shape({ years, used, mode, truth, fixed }), [years, used, mode, truth, fixed])
  return <><m.default {...props} s={s} D={years[used]} fresh={years} onLost={props.onFail} />
    {s.above > 0 && <p className="note above">{s.above} of {years[used].paths.length} futures {s.above === 1 ? 'goes' : 'go'} above this view. The CSV download has all of them in full.</p>}</>
} })))

export default function Futures3D(props) {
  return <div className="box3d"><p className="cap">{props.label}, t CO₂/ha {props.mode === 'cumulative' ? 'since the start' : 'per quarter'}</p>
    <Quiet onFail={props.onFail} wait={<div className="fan3d" />}><Suspense fallback={<div className="fan3d" />}><Scene {...props} /></Suspense></Quiet></div>
}
