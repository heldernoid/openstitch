import type { ReactElement, ReactNode } from 'react'
import { useEffect, useRef, useState } from 'react'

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
      {open && <div className={`pop ${className}`}>{children(() => setOpen(false))}</div>}
    </span>
  )
}
