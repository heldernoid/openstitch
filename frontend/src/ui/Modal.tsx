import type { ReactElement, ReactNode } from 'react'
import { useEffect, useRef } from 'react'
import { IconButton } from './Icon'

interface ModalProps {
  title: string
  wide?: number
  onClose: () => void
  children: ReactNode
}

export function Modal({ title, wide, onClose, children }: ModalProps): ReactElement {
  const box = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = box.current
    if (dialog && !dialog.open) dialog.showModal()
    return () => dialog?.close()
  }, [])
  return (
    <dialog
      ref={box}
      className="modal"
      aria-label={title}
      style={wide ? ({ '--wide': `${wide}px` } as React.CSSProperties) : undefined}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onMouseDown={(e) => e.target === box.current && onClose()}
    >
      <header className="modal-head">
        <h2>{title}</h2>
        <IconButton icon="close" label="Close" onClick={onClose} />
      </header>
      <div className="modal-body">{children}</div>
    </dialog>
  )
}
