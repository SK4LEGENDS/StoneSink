import { useLayoutEffect, useRef, useState } from 'react'

export default function useWidth() {
  const ref = useRef(null), [w, setW] = useState(0)
  useLayoutEffect(() => {
    const o = new ResizeObserver(([e]) => setW(Math.round(e.contentRect.width)))
    setW(Math.round(ref.current.getBoundingClientRect().width))
    o.observe(ref.current)
    return () => o.disconnect()
  }, [])
  return [ref, w]
}
