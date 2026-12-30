import useWidth from './useWidth.js'

/** Lines of error (or coverage) against years measured. series: [{name, cls, points: [[year, value]]}] */
export default function ScoreChart({ series, title, limit, limitLabel, max, min = 0, step }) {
  const [ref, W] = useWidth(), H = 320, L = 52, R = 16, T = 40, B = 48
  const X = y => L + 10 + (W - L - R - 20) * y / 5, Y = v => T + (H - T - B) * (1 - (v - min) / (max - min))
  const ticks = []
  for (let v = min; v <= max + 1e-9; v += step) ticks.push(v)
  const pc = v => Math.round(100 * v) + '%'
  return <div className="chart" ref={ref} style={{ height: H }}>{W > 0 && <svg width={W} height={H} role="img" aria-label={`${title}. The table below has the same numbers.`}>
    <text x={8} y={20}>{title}</text>
    {ticks.map(v => <g key={v}><line className="rule" x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} /><text x={L - 8} y={Y(v) + 4} textAnchor="end">{pc(v)}</text></g>)}
    {limit.length === 2 && <rect className="zone" x={L} width={W - L - R} y={Y(limit[1])} height={Y(limit[0]) - Y(limit[1])} />}
    {limit.length === 1 && <line className="limitline" x1={L} x2={W - R} y1={Y(limit[0])} y2={Y(limit[0])} />}
    <text className="limit" x={W - R - 6} y={Y(limit.at(-1)) - 6} textAnchor="end">{limitLabel}</text>
    {[0, 1, 2, 3, 4, 5].map(y => <text key={y} x={X(y)} y={H - B + 20} textAnchor="middle">{y}</text>)}
    <text x={(L + W - R) / 2} y={H - 6} textAnchor="middle">Years measured</text>
    {series.map(s => <g key={s.name} className={'s ' + s.cls}>
      <path d={'M' + s.points.map(([x, v]) => `${X(x)},${Y(v)}`).join('L')} />
      {s.points.map(([x, v]) => <circle key={x} cx={X(x)} cy={Y(v)} r={4}><title>{`${s.name}, ${x} years: ${pc(v)}`}</title></circle>)}</g>)}
  </svg>}</div>
}
