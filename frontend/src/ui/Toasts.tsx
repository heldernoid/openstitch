import type { ReactElement } from 'react'
import { useUi } from '../store/ui'
import { IconButton } from './Icon'

export function Toasts(): ReactElement {
  const toasts = useUi((s) => s.toasts)
  const drop = useUi((s) => s.drop)
  return (
    <div className="toasts" role="status">
      {toasts.map((t) => (
        <div key={t.id} className={`toast ${t.bad ? 'bad' : ''}`}>
          <span>{t.text}</span>
          <IconButton icon="close" label="Close" onClick={() => drop(t.id)} />
        </div>
      ))}
    </div>
  )
}
