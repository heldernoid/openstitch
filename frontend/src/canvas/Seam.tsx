import type { ReactElement } from 'react'
import type { EdgeProps } from '@xyflow/react'

/** A link between two screens, sewn over their tops. */
export function Seam({ sourceX, sourceY, targetX, targetY }: EdgeProps): ReactElement {
  const away = Math.hypot(targetX - sourceX, targetY - sourceY)
  const up = 50 + Math.min(280, away * 0.2)
  // Seams next to each other don't share a hole.
  const [from, to] = [sourceX + Math.sign(targetX - sourceX) * 14, targetX - Math.sign(targetX - sourceX) * 14]
  return <path className="seam-edge" d={`M${from} ${sourceY}C${from} ${sourceY - up} ${to} ${targetY - up} ${to} ${targetY}`} />
}
