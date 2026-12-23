import type { ReactElement, ReactNode } from 'react'
import { useCallback, useEffect, useRef, useState } from 'react'

interface PopProps {
  /** The button. It gets what it needs to open the menu. */
  button: (props: { 'aria-expanded': boolean; onClick: () => void }) => ReactElement
  children: (close: () => void) => ReactNode
  className?: string
}

/** Something that opens next to a button, and closes when you're done with it. */
export function Pop({ button, children, className = 'down end' }: PopProps): ReactElement {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLSpanElement>(null)
  // Opens on the other side when there's no room for it, and never reaches past the window.
  const fit = useCallback((pop: HTMLDivElement | null) => {
    if (!pop || !box.current) return
    const at = box.current.getBoundingClientRect()
    const above = at.top - 16
    const below = window.innerHeight - at.bottom - 16
    const up = pop.classList.contains('up')
    const [here, there] = up ? [above, below] : [below, above]
    const flip = here < 320 && here < pop.offsetHeight && there > here
    if (flip) {
      pop.classList.toggle('up', !up)
      pop.classList.toggle('down', up)
    }
    const own = parseFloat(getComputedStyle(pop).maxHeight)
    const room = Math.max(160, flip ? there : here)
    if (Number.isNaN(own) || own > room) {
      pop.style.maxHeight = `${room}px`
      if (pop.scrollHeight > room) pop.style.overflowY = 'auto'
    }
    const { left, right } = pop.getBoundingClientRect()
    const aside = left < 8 ? 8 - left : Math.min(0, window.innerWidth - 8 - right)
    if (aside) pop.style.translate = `${aside}px 0`
  }, [])
  useEffect(() => {
    if (!open) return
    const away = (e: PointerEvent) => !box.current?.contains(e.target as Node) && setOpen(false)
    const key = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.stopPropagation()
      setOpen(false)
    }
    window.addEventListener('pointerdown', away, true)
    window.addEventListener('keydown', key, true)
    // A click in a screen's frame doesn't reach us, but the window losing focus does.
    const blur = () => setOpen(false)
    window.addEventListener('blur', blur)
    return () => {
      window.removeEventListener('pointerdown', away, true)
      window.removeEventListener('keydown', key, true)
      window.removeEventListener('blur', blur)
    }
  }, [open])
  return (
    <span className="anchor" ref={box}>
      {button({ 'aria-expanded': open, onClick: () => setOpen(!open) })}
      {open && (
        <div ref={fit} className={`pop ${className}`}>
          {children(() => setOpen(false))}
        </div>
      )}
    </span>
  )
}
