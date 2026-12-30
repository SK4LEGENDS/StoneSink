import { createContext, useContext, useEffect, useRef, useState } from 'react'

const Motion = createContext({ moving: true, live: true, seen: true })
export const useMotion = () => useContext(Motion)

/** One full-width section. Its visuals start when it is first seen and rest while it is off screen. */
export default function Topic({ id, title, tone = '', moving, children }) {
  const ref = useRef(null), [seen, setSeen] = useState(false), [live, setLive] = useState(false)
  useEffect(() => {
    const o = new IntersectionObserver(([e]) => { setLive(e.isIntersecting); if (e.isIntersecting) setSeen(true) }, { rootMargin: '-22% 0px -22% 0px' })
    o.observe(ref.current)
    return () => o.disconnect()
  }, [])
  return <section id={id} ref={ref} className={`topic ${tone}${seen ? ' seen' : ''}${live && moving ? ' live' : ''}`} aria-labelledby={id + '-h'}>
    <div className="in"><h2 id={id + '-h'}>{title}</h2><Motion.Provider value={{ moving, live, seen }}>{children}</Motion.Provider></div>
  </section>
}
