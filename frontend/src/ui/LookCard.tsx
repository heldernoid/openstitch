import type { ReactElement } from 'react'
import type { Design } from '../lib/api'

interface LookCardProps {
  name: string
  design: Pick<Design, 'colors' | 'fonts' | 'radius' | 'weight'>
  chosen: boolean
  onClick: () => void
}

/** A design as a small face: its paper, its type, its colours. */
export function LookCard({ name, design, chosen, onClick }: LookCardProps): ReactElement {
  const c = design.colors
  return (
    <button type="button" className="look-card" aria-pressed={chosen} onClick={onClick}>
      <div className="look-face" style={{ background: c.background, color: c['on-background'] }}>
        <b style={{ fontFamily: `'${design.fonts.headline}', var(--sans)`, fontWeight: design.weight }}>Aa</b>
        <span>
          <i style={{ background: c.primary, borderRadius: design.radius }} />
          <i style={{ background: c.accent, borderRadius: design.radius }} />
          <i style={{ background: c.surface, borderRadius: design.radius, boxShadow: `inset 0 0 0 1px ${c.border}` }} />
        </span>
      </div>
      <div>{name}</div>
    </button>
  )
}
