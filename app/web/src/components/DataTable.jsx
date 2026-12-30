import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { filled } from '../lib/format.js'

/** Mark cells the server would refuse, before the user runs the forecast. */
function problem(k, v) {
  if (!filled(v)) return k === 'week' ? 'Week is needed' : ''
  if (['na', 'nan', '-'].includes(String(v).trim().toLowerCase())) return ''
  const x = Number(v), base = k.replace('ctrl_', '')
  if (!Number.isFinite(x)) return 'Not a number'
  if (k === 'week') return Number.isInteger(x) && x >= 1 && x <= 260 ? '' : 'Use a whole week from 1 to 260'
  if (base === 'pH') return x >= 0 && x <= 14 ? '' : 'pH runs from 0 to 14'
  return x < 0 && !['Alk', 'temp_c'].includes(base) ? 'Cannot be negative' : ''
}

const Row = memo(function Row({ row, n, cols, onCell, onRemove }) {
  const blank = !cols.some(c => c.key !== 'quarter' && filled(row[c.key]))
  return <tr>
    {cols.map(({ key, name }) => {
      if (key === 'quarter') return <td key={key} className="n">{row.quarter}</td>
      const bad = blank ? '' : problem(key, row[key])
      return <td key={key}><input type="text" inputMode="decimal" value={row[key] ?? ''} data-k={key} title={bad || undefined}
        aria-label={`${name}, row ${n + 1}${bad ? ': ' + bad : ''}`} aria-invalid={!!bad} onChange={e => onCell(n, key, e.target.value)} /></td>
    })}
    {onRemove && <td><button className="quiet" aria-label={`Remove row ${n + 1}`} onClick={() => onRemove(n)}>Remove</button></td>}
  </tr>
})

/** Full-size table editor in a dialog. `groups` adds tabs, for example treated and untreated samples. */
export default function DataTable({ title, note, rows, cols, groups, onChange, onClose, canAdd }) {
  const dialog = useRef(null), body = useRef(null), [group, setGroup] = useState(0)
  useEffect(() => { dialog.current.showModal() }, [])
  const shown = useMemo(() => groups ? cols.filter(c => c.group === undefined || c.group === group) : cols, [cols, groups, group])
  const onCell = useCallback((n, k, v) => onChange(rs => rs.map((r, i) => i === n ? { ...r, [k]: v } : r)), [onChange])
  const onRemove = useCallback(n => onChange(rs => rs.filter((_, i) => i !== n)), [onChange])
  function paste(e) {
    const text = e.clipboardData.getData('text'), k0 = shown.findIndex(c => c.key === e.target.dataset.k)
    if (k0 < 0 || !/[\t\n]/.test(text.trim())) return
    e.preventDefault()
    const r0 = [...body.current.children].indexOf(e.target.closest('tr'))
    const block = text.replace(/\r/g, '').replace(/\n$/, '').split('\n').map(l => l.split('\t'))
    onChange(rs => {
      const next = rs.map(r => ({ ...r }))
      block.forEach((cells, i) => {
        if (!next[r0 + i]) { if (!canAdd) return; next.push({}) }
        cells.forEach((v, j) => { const c = shown[k0 + j]; if (c && c.key !== 'quarter') next[r0 + i][c.key] = v.trim() })
      })
      return next
    })
  }
  function add() {
    onChange(rs => [...rs, {}])
    setTimeout(() => body.current?.querySelector('tr:last-child input')?.focus())
  }
  return <dialog ref={dialog} className="editor" aria-labelledby="editor-title" onClose={onClose}>
    <div className="editor-head"><div><h2 id="editor-title">{title}</h2><p className="note">{note}</p></div>
      <button className="btn go" onClick={() => dialog.current.close()}>Done</button></div>
    {groups && <div className="seg" role="group" aria-label="Samples from">{groups.map((g, i) => <button key={g} aria-pressed={i === group} onClick={() => setGroup(i)}>{g}</button>)}</div>}
    <div className="grid" tabIndex={0} role="region" aria-label={title}>
      <table><thead><tr>{shown.map(c => <th key={c.key} scope="col">{c.name}</th>)}{canAdd && <th><span className="sr">Remove</span></th>}</tr></thead>
        <tbody ref={body} onPaste={paste}>
          {rows.map((r, i) => <Row key={i} row={r} n={i} cols={shown} onCell={onCell} onRemove={canAdd ? onRemove : null} />)}
        </tbody></table>
      {!rows.length && <p className="none">No samples yet. Add a row, or close this and upload a CSV.</p>}
    </div>
    {canAdd && <button className="btn" onClick={add}>Add a row</button>}
  </dialog>
}
