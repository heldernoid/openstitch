import type { ReactElement } from 'react'
import { useEffect, useRef, useState } from 'react'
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

/** A screen as a real page. A new version loads behind the old one, so changing it never shows an empty page. */
export function Frame(props: FrameProps): ReactElement {
  const [shown, setShown] = useState('')
  const codes = shown && shown !== props.code ? [shown, props.code] : [props.code]
  return (
    <>
      {codes.map((code) => (
        <Page key={code} {...props} code={code} ready={code === shown} onReady={() => setShown(code)} />
      ))}
    </>
  )
}

/** Time for the styles to be worked out after a page has loaded. */
const SETTLE = 120

function Page({ code, body, device, height, mode, vars, title, onMessage, ready, onReady }: FrameProps & { ready: boolean; onReady: () => void }): ReactElement {
  const frame = useRef<HTMLIFrameElement>(null)
  const now = useRef({ mode, vars, body, onMessage })
  now.current = { mode, vars, body, onMessage }
  const sent = useRef(0)
  const settling = useRef<ReturnType<typeof setTimeout>>(undefined)

  useEffect(() => {
    const hear = (event: MessageEvent) => {
      const message = heardFrom(event, frame.current)
      if (message) now.current.onMessage?.(message)
    }
    window.addEventListener('message', hear)
    return () => {
      window.removeEventListener('message', hear)
      clearTimeout(settling.current)
    }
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
      style={{ width: DEVICES[device].width, height, transform: `scale(${SCALE})`, opacity: ready ? 1 : 0 }}
      onLoad={() => {
        order(frame.current, { type: 'mode', mode: now.current.mode })
        if (now.current.vars) order(frame.current, { type: 'vars', vars: now.current.vars })
        if (now.current.body !== undefined) order(frame.current, { type: 'body', html: now.current.body })
        settling.current = setTimeout(onReady, SETTLE)
      }}
    />
  )
}
