import { Icon } from '../../lib/icons.jsx'

/** Flowchart: boxes joined by wires, with dots travelling along them. items: [{icon, name, text, cls}] */
export default function Flow({ items, label, cls = '' }) {
  return <ol className={'chain ' + cls} aria-label={label} style={{ '--n': items.length }}>{items.map((x, i) => <li key={x.name} className={x.cls} style={{ '--i': i }}>
    {i > 0 && <i className="wire" aria-hidden="true"><u /><u /><u /></i>}
    <span className="badge"><Icon d={x.icon} size={28} /></span><b>{x.name}</b><p>{x.text}</p></li>)}</ol>
}
