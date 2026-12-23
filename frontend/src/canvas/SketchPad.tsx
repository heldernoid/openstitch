import type { ReactElement } from 'react'
import { useEffect, useRef, useState } from 'react'
import { Icon, IconButton, type IconName } from '../ui/Icon'
import { Modal } from '../ui/Modal'

type Tool = 'pen' | 'line' | 'rect' | 'ellipse' | 'arrow' | 'text' | 'eraser'
type Point = [number, number]

interface Mark {
  tool: Tool
  ink: string
  size: number
  points: Point[]
  text?: string
}

const TOOLS: [Tool, IconName, string][] = [
  ['pen', 'pen', 'Pen'],
  ['rect', 'rect', 'Box'],
  ['ellipse', 'ellipse', 'Circle'],
  ['line', 'line', 'Line'],
  ['arrow', 'arrow', 'Arrow'],
  ['text', 'text', 'Words'],
  ['eraser', 'eraser', 'Eraser'],
]
// Ink on paper. The drawing is sent as a picture, so these don't follow the theme.
const INKS: [string, string][] = [
  ['#1b1e24', 'Black'],
  ['#c8322f', 'Red'],
  ['#1f49d6', 'Blue'],
  ['#1c7c4f', 'Green'],
  ['#e39a12', 'Yellow'],
  ['#8a93a3', 'Grey'],
]
const PAPER = '#ffffff'
const WIDTH = 1280
const HEIGHT = 800

function draw(ctx: CanvasRenderingContext2D, { tool, ink, size, points, text }: Mark) {
  const [a, b] = [points[0], points[points.length - 1]]
  ctx.strokeStyle = tool === 'eraser' ? PAPER : ink
  ctx.fillStyle = ink
  ctx.lineWidth = tool === 'eraser' ? size * 9 : size
  ctx.lineCap = ctx.lineJoin = 'round'
  ctx.beginPath()
  if (tool === 'text') {
    ctx.font = `${size * 7}px sans-serif`
    ctx.fillText(text ?? '', a[0], a[1])
    return
  }
  if (tool === 'rect') ctx.rect(a[0], a[1], b[0] - a[0], b[1] - a[1])
  else if (tool === 'ellipse') {
    ctx.ellipse((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, Math.abs(b[0] - a[0]) / 2, Math.abs(b[1] - a[1]) / 2, 0, 0, Math.PI * 2)
  } else {
    ctx.moveTo(...a)
    const all = tool === 'pen' || tool === 'eraser' ? points : [b]
    all.forEach((p) => ctx.lineTo(...p))
    if (tool === 'arrow') {
      const angle = Math.atan2(b[1] - a[1], b[0] - a[0])
      for (const side of [-0.5, 0.5]) {
        ctx.moveTo(...b)
        ctx.lineTo(b[0] - 22 * Math.cos(angle + side), b[1] - 22 * Math.sin(angle + side))
      }
    }
  }
  ctx.stroke()
}

export function SketchPad({ onClose, onDone }: { onClose: () => void; onDone: (picture: Blob) => void }): ReactElement {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [tool, setTool] = useState<Tool>('pen')
  const [ink, setInk] = useState(INKS[0][0])
  const [size, setSize] = useState(4)
  const [marks, setMarks] = useState<Mark[]>([])
  const [now, setNow] = useState<Mark | null>(null)
  const [writing, setWriting] = useState<{ at: Point; text: string } | null>(null)

  useEffect(() => {
    const ctx = canvas.current?.getContext('2d')
    if (!ctx) return
    ctx.fillStyle = PAPER
    ctx.fillRect(0, 0, WIDTH, HEIGHT)
    marks.forEach((m) => draw(ctx, m))
    if (now) draw(ctx, now)
  }, [marks, now])

  function at(e: React.PointerEvent): Point {
    const box = e.currentTarget.getBoundingClientRect()
    return [((e.clientX - box.left) * WIDTH) / box.width, ((e.clientY - box.top) * HEIGHT) / box.height]
  }

  function write() {
    if (writing?.text.trim()) setMarks((m) => [...m, { tool: 'text', ink, size, points: [writing.at], text: writing.text }])
    setWriting(null)
  }

  return (
    <Modal title="Sketch it" wide={1060} onClose={onClose}>
      <div className="sketch-tools">
        {TOOLS.map(([id, icon, label]) => (
          <IconButton key={id} icon={icon} label={label} aria-pressed={tool === id} onClick={() => setTool(id)} />
        ))}
        <span className="line" />
        {INKS.map(([color, label]) => (
          <button type="button" key={color} className="ink" aria-label={label} title={label} aria-pressed={ink === color} style={{ background: color }} onClick={() => setInk(color)} />
        ))}
        <span className="line" />
        <div className="seg" role="group" aria-label="How thick">
          {[2, 4, 8].map((s) => (
            <button type="button" key={s} aria-pressed={size === s} onClick={() => setSize(s)}>
              {s === 2 ? 'Thin' : s === 4 ? 'Medium' : 'Thick'}
            </button>
          ))}
        </div>
        <span className="line" />
        <IconButton icon="undo" label="Undo" disabled={!marks.length} onClick={() => setMarks(marks.slice(0, -1))} />
        <IconButton icon="trash" label="Start over" disabled={!marks.length} onClick={() => setMarks([])} />
      </div>
      <div className="paper">
        <canvas
          ref={canvas}
          width={WIDTH}
          height={HEIGHT}
          onPointerDown={(e) => {
            if (tool === 'text') {
              e.preventDefault()
              write()
              return setWriting({ at: at(e), text: '' })
            }
            e.currentTarget.setPointerCapture(e.pointerId)
            setNow({ tool, ink, size, points: [at(e)] })
          }}
          onPointerMove={(e) => {
            if (now) setNow({ ...now, points: [...now.points, at(e)] })
          }}
          onPointerUp={() => {
            if (now) setMarks([...marks, now])
            setNow(null)
          }}
        />
        {writing && (
          <input
            autoFocus
            aria-label="Words"
            style={{ left: `${(writing.at[0] / WIDTH) * 100}%`, top: `calc(${(writing.at[1] / HEIGHT) * 100}% - 1.5em)`, color: ink }}
            value={writing.text}
            onChange={(e) => setWriting({ ...writing, text: e.target.value })}
            onBlur={write}
            onKeyDown={(e) => {
              if (e.key === 'Enter') write()
            }}
          />
        )}
      </div>
      <div className="modal-foot">
        <button
          type="button"
          className="btn main"
          disabled={!marks.length}
          onClick={() => canvas.current?.toBlob((picture) => picture && onDone(picture), 'image/png')}
        >
          <Icon name="check" />
          Use this sketch
        </button>
      </div>
    </Modal>
  )
}
