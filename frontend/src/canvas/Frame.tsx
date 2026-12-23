import type { ReactElement } from 'react'
import { useEffect, useRef } from 'react'
import { heardFrom, order, withBridge, type FrameMessage, type FrameMode } from '../lib/bridge'
import { SCALE } from '../lib/layout'
import { DEVICES } from '../lib/words'
import type { Device } from '../lib/api'

interface FrameProps {
  /** A whole page. When it changes, the frame starts over. */
  code: string
  /** Only what's in it, while it's being drawn. This doesn't start over. */
  body?: string
  device: Device
  height: number
  mode: FrameMode
  vars?: Record<string, string> | null
  title: string
  onMessage?: (message: FrameMessage) => void
}

/** A screen as a real page. */
export function Frame({ code, body, device, height, mode, vars, title, onMessage }: FrameProps): ReactElement {
  const frame = useRef<HTMLIFrameElement>(null)
  const now = useRef({ mode, vars, body, onMessage })
  now.current = { mode, vars, body, onMessage }
  const sent = useRef(0)

  useEffect(() => {
    const hear = (event: MessageEvent) => {
      const message = heardFrom(event, frame.current)
      if (message) now.current.onMessage?.(message)
    }
    window.addEventListener('message', hear)
    return () => window.removeEventListener('message', hear)
  }, [])

  useEffect(() => order(frame.current, { type: 'mode', mode }), [mode])
  useEffect(() => {
    if (vars) order(frame.current, { type: 'vars', vars })
  }, [vars])
  useEffect(() => {
    if (body === undefined) return
    // A few times a second is live enough, and leaves time to draw.
    const wait = Math.max(0, 220 - (Date.now() - sent.current))
    const timer = setTimeout(() => {
      sent.current = Date.now()
      order(frame.current, { type: 'body', html: body })
    }, wait)
    return () => clearTimeout(timer)
  }, [body])

  return (
    <iframe
      ref={frame}
      title={title}
      sandbox="allow-scripts"
      srcDoc={withBridge(code, DEVICES[device].height)}
      style={{ width: DEVICES[device].width, height, transform: `scale(${SCALE})` }}
      onLoad={() => {
        order(frame.current, { type: 'mode', mode: now.current.mode })
        if (now.current.vars) order(frame.current, { type: 'vars', vars: now.current.vars })
        if (now.current.body !== undefined) order(frame.current, { type: 'body', html: now.current.body })
      }}
    />
  )
}
