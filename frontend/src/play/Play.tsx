import type { ReactElement } from 'react'
import { useEffect, useRef, useState } from 'react'
import { projects } from '../lib/api'
import type { Device } from '../lib/api'
import { DEVICES } from '../lib/words'
import { useProject } from '../store/project'
import { useUi } from '../store/ui'
import { Icon, IconButton } from '../ui/Icon'
import { ExportMenu } from './ExportMenu'

/** The very app that gets exported, to use here. */
export function Play({ start }: { start: string }): ReactElement | null {
  const project = useProject((s) => s.project)
  const play = useUi((s) => s.play)
  const frame = useRef<HTMLIFrameElement>(null)
  const [at, setAt] = useState(start)
  const [device, setDevice] = useState<Device>(project?.device ?? 'desktop')

  useEffect(() => {
    const hear = (event: MessageEvent) => {
      if (event.source !== frame.current?.contentWindow) return
      const told = (event.data as { openstitch?: { type: string; screen?: string } } | null)?.openstitch
      if (told?.type === 'at' && told.screen) setAt(told.screen)
      if (told?.type === 'key') play(null)
    }
    const key = (event: KeyboardEvent) => event.key === 'Escape' && play(null)
    window.addEventListener('message', hear)
    window.addEventListener('keydown', key)
    frame.current?.focus()
    return () => {
      window.removeEventListener('message', hear)
      window.removeEventListener('keydown', key)
    }
  }, [play])

  if (!project) return null
  const tell = (order: object) => frame.current?.contentWindow?.postMessage({ openstitch: order }, '*')
  const source = projects.appUrl(project.id, start)
  return (
    <div className="play" role="dialog" aria-label={`Using ${project.name}`}>
      <div className="play-bar">
        <button type="button" className="btn small" aria-label="Back to the canvas" onClick={() => play(null)}>
          <Icon name="back" size={16} />
          Canvas
        </button>
        <b className="hide-small">{project.name}</b>
        <select className="select" aria-label="Go to a screen" value={at} onChange={(e) => tell({ type: 'go', to: e.target.value })}>
          {project.screens
            .filter((s) => !s.take_of)
            .map((s) => (
              <option key={s.id}>{s.name}</option>
            ))}
        </select>
        <IconButton icon="restart" label="Start over" onClick={() => tell({ type: 'reset', to: start })} />
        <span className="room" />
        <div className="seg hide-small" role="group" aria-label="Size">
          {(Object.keys(DEVICES) as Device[]).map((d) => (
            <button type="button" key={d} aria-label={DEVICES[d].label} title={DEVICES[d].label} aria-pressed={device === d} onClick={() => setDevice(d)}>
              <Icon name={d} size={16} />
            </button>
          ))}
        </div>
        <a className="icon-btn hide-small" href={source} target="_blank" rel="noreferrer" aria-label="Open in a new tab" title="Open in a new tab">
          <Icon name="open" />
        </a>
        <ExportMenu />
      </div>
      <div className={`play-stage ${device}`}>
        <iframe ref={frame} title={project.name} src={source} sandbox="allow-scripts allow-forms allow-popups allow-modals" />
      </div>
    </div>
  )
}
