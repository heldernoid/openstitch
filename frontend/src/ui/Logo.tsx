import type { ReactElement } from 'react'
import { Mark } from './Cloth'

export function Logo(): ReactElement {
  return (
    <span className="logo">
      <Mark />
      OpenStitch
    </span>
  )
}
