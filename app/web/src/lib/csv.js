export function parse(text) {
  const lines = text.replace(/^\uFEFF/, '').split(/\r?\n/).filter(l => l.replace(/[,;\t\s]/g, ''))
  if (lines.length < 2) throw Error('The file needs a header row and at least one data row.')
  const d = ['\t', ';', ','].find(c => lines[0].includes(c)) ?? ','
  const cut = l => l.split(d).map(v => v.trim().replace(/^"|"$/g, ''))
  return { head: cut(lines[0]), rows: lines.slice(1).map(cut) }
}

/** File -> rows with the wanted keys. The first key must be there. */
export async function readRows(file, keys) {
  try {
    const { head, rows } = parse(await file.text())
    const at = keys.map(k => head.findIndex(h => h.toLowerCase() === k.toLowerCase()))
    if (at[0] < 0) throw Error(`No “${keys[0]}” column. Expected columns: ${keys.join(', ')}.`)
    if (at.slice(1).every(i => i < 0)) throw Error(`None of these columns were found: ${keys.slice(1).join(', ')}.`)
    return rows.map(r => Object.fromEntries(keys.flatMap((k, i) => at[i] < 0 ? [] : [[k, r[at[i]] ?? '']])))
  } catch (e) { throw Error(`${file.name}: ${e.message}`) }
}

export function save(name, rows) {
  const a = document.createElement('a')
  a.download = name
  a.href = URL.createObjectURL(new Blob([rows.map(r => r.join(',')).join('\n') + '\n'], { type: 'text/csv' }))
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
