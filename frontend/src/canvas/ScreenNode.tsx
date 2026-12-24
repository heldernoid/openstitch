import type { ReactElement } from 'react'
import { memo, useState } from 'react'
import { Handle, Position, useReactFlow, type NodeProps, type Node } from '@xyflow/react'
import { shotUrl } from '../lib/api'
import type { Device } from '../lib/api'
import type { FrameMessage } from '../lib/bridge'
import { SCALE } from '../lib/layout'
import { buildSrcdoc } from '../lib/legacy'
import { DEVICES } from '../lib/words'
import { useProject } from '../store/project'
import { useRuns } from '../store/run'
import { useUi } from '../store/ui'
import { Icon } from '../ui/Icon'
import { Frame } from './Frame'

export type SheetNode = Node<{ name: string; device: Device; takeOf: string | null }, 'sheet'>

interface Box {
  left: number
  top: number
  width: number
  height: number
}

const placed = (r: Box) => ({ left: r.left * SCALE, top: r.top * SCALE, width: r.width * SCALE, height: r.height * SCALE })

export const ScreenNode = memo(function ScreenNode({ id, data }: NodeProps<SheetNode>): ReactElement {
  const screen = useProject((s) => s.project?.screens.find((x) => x.id === id))
  const head = useProject((s) => s.project?.head ?? '')
  const stale = useProject((s) => s.stale.has(id))
  const trying = useProject((s) => s.trying)
  const drawing = useRuns((s) => s.drawing[data.name])
  const selected = useUi((s) => s.selected === id)
  const pointing = useUi((s) => s.pointing)
  const pointed = useUi((s) => (s.pointed?.screen === id ? s.pointed.element : null))
  const [hover, setHover] = useState<{ rect: Box; name: string } | null>(null)
  const [drawn, setDrawn] = useState(0)
  const flow = useReactFlow()

  const ours = screen?.framework === 'html_tailwind'
  const size = DEVICES[data.device]
  const inked = Boolean(drawing?.code)
  const height = Math.max(size.height, inked ? drawn : (screen?.height ?? 0))
  const alive = Boolean(screen && (stale || !screen.shot || (ours && (pointing || trying))))

  function hear(message: FrameMessage) {
    if (message.type === 'height') setDrawn(Math.min(message.height, 6000))
    if (message.type === 'hover') setHover(message.rect ? { rect: message.rect, name: message.name } : null)
    if (message.type === 'point') useUi.getState().point(id, message.element)
    if (message.type === 'key') useUi.getState().setPointing(false)
    if (message.type === 'wheel') {
      const v = flow.getViewport()
      if (message.zoom) void flow.zoomTo(Math.min(2, Math.max(0.05, v.zoom * Math.exp(-message.dy / 200))))
      else void flow.setViewport({ ...v, x: v.x - message.dx, y: v.y - message.dy })
    }
  }

  const warn = screen?.problems.length ?? 0
  return (
    <>
      <div className={`sheet-head ${data.takeOf ? 'take' : ''}`} style={{ transform: 'scale(calc(1 / var(--zoom)))', width: 'calc(100% * var(--zoom))' }}>
        {!data.takeOf && <Icon name={data.device} size={16} />}
        <b title={data.name}>{data.name}</b>
        {warn > 0 && !drawing && <span className="warn-dot" title={`${warn} measured on this screen`} />}
        {data.takeOf && screen && (
          <button
            type="button"
            className="btn small nodrag"
            aria-label={`Keep ${data.name}`}
            title="Use this version instead"
            onClick={(e) => {
              e.stopPropagation()
              void useProject.getState().keepTake(id)
            }}
          >
            Keep
          </button>
        )}
      </div>
      <div className="sheet" style={{ width: size.width * SCALE, height: height * SCALE }}>
        {screen?.shot && !inked && <img src={shotUrl(screen.shot)} alt={alive ? '' : screen.name} width={size.width * SCALE} draggable={false} />}
        {inked ? (
          <Frame code={`<!DOCTYPE html><html>${head}<body></body></html>`} body={drawing.code} device={data.device} height={height} mode="still" title={`${data.name}, being drawn`} onMessage={hear} />
        ) : alive && screen ? (
          <Frame
            code={ours ? screen.code : buildSrcdoc(screen.framework, screen.code)}
            device={data.device}
            height={height}
            mode={pointing && ours ? 'point' : 'still'}
            vars={trying}
            title={screen.name}
            onMessage={hear}
          />
        ) : screen?.shot ? null : (
          <div className="waiting-sheet">{drawing ? 'Starting' : 'Next in line'}</div>
        )}
        {(!pointing || !ours) && <div className="cover" />}
        {pointing && hover && (
          <div className="hover-box" style={placed(hover.rect)}>
            <span>{hover.name}</span>
          </div>
        )}
        {pointed && <div className="hover-box on" style={placed(pointed.rect)} />}
      </div>
      {(selected || drawing) && (
        <svg className={`sheet-seam ${drawing ? 'agent' : ''}`} aria-hidden="true">
          <rect rx="12" />
        </svg>
      )}
      <Handle type="source" position={Position.Top} isConnectable={false} style={{ opacity: 0, top: -4, left: '78%' }} />
      <Handle type="target" position={Position.Top} isConnectable={false} style={{ opacity: 0, top: -4, left: '78%' }} />
    </>
  )
})
