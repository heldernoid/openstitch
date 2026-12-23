import type { ReactElement } from 'react'
import { useEffect, useRef } from 'react'
import { drape } from './cloth'
import type { Theme } from './themes'

/** The cloth behind the front page. It moves as slowly as cloth in a draught, and only while it's seen. */
export function Silk({ theme }: { theme: Theme }): ReactElement {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const canvas = ref.current
    if (!canvas) return
    let time = 0
    let next = 0
    let before = 0
    let seen = true
    let slow = 0
    const paint = () => drape(canvas, theme, time, 1)
    // The folds are soft, so a smaller picture stretched looks the same and costs a fraction.
    const fit = new ResizeObserver(() => {
      const scale = Math.min(0.6, 1100 / canvas.clientWidth)
      canvas.width = Math.round(canvas.clientWidth * scale)
      canvas.height = Math.round(canvas.clientHeight * scale)
      paint()
    })
    fit.observe(canvas)
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return () => fit.disconnect()

    const step = (now: number) => {
      next = 0
      if (!seen || document.hidden || slow > 5) return
      next = requestAnimationFrame(step)
      if (now - before < 40) return
      time += Math.min(0.1, (now - before) / 1000)
      before = now
      const from = performance.now()
      if (!paint()) slow = 99
      // Without a graphics card this is work for the processor, and the model needs that more.
      slow = performance.now() - from > 14 ? slow + 1 : Math.max(0, slow - 0.2)
    }
    const go = () => {
      if (!next) next = requestAnimationFrame(step)
    }
    const watch = new IntersectionObserver(([entry]) => {
      seen = entry.isIntersecting
      go()
    })
    watch.observe(canvas)
    document.addEventListener('visibilitychange', go)
    return () => {
      cancelAnimationFrame(next)
      fit.disconnect()
      watch.disconnect()
      document.removeEventListener('visibilitychange', go)
    }
  }, [theme])
  return <canvas className="silk" ref={ref} aria-hidden="true" />
}
