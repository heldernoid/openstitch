import type { ReactElement } from 'react'
import { useEffect, useMemo, useRef } from 'react'
import { applyNodeChanges, ReactFlow, ReactFlowProvider, useNodesInitialized, useReactFlow, useStore, type Edge } from '@xyflow/react'
import '@xyflow/react/dist/base.css'
import { useState } from 'react'
import { Directions } from '../agent/Directions'
import { arrange, asItem, seams, type Item } from '../lib/layout'
import { useProject } from '../store/project'
import { useRuns, waiting } from '../store/run'
import { useUi } from '../store/ui'
import { IconButton } from '../ui/Icon'
import { ScreenNode, type SheetNode } from './ScreenNode'
import { Seam } from './Seam'

const NODES = { sheet: ScreenNode }
const EDGES = { seam: Seam }

function Tools(): ReactElement {
  const flow = useReactFlow()
  const zoom = useStore((s) => s.transform[2])
  const history = useProject((s) => s.history)
  const undo = useProject((s) => s.undo)
  const many = useProject((s) => (s.project?.screens.length ?? 0) > 1)
  const allSeams = useUi((s) => s.allSeams)
  const toggleSeams = useUi((s) => s.toggleSeams)
  const live = useRuns((s) => s.live !== null)
  return (
    <div className="board-tools">
      <IconButton icon="undo" label={history.undo ? `Undo: ${history.undo}` : 'Undo'} disabled={!history.undo || live} onClick={() => void undo()} />
      <IconButton icon="redo" label={history.redo ? `Do again: ${history.redo}` : 'Do again'} disabled={!history.redo || live} onClick={() => void undo(true)} />
      <span className="line" />
      <IconButton icon="minus" label="Smaller" onClick={() => void flow.zoomOut({ duration: 150 })} />
      <span className="zoom">{Math.round(zoom * 100)}%</span>
      <IconButton icon="plus" label="Larger" onClick={() => void flow.zoomIn({ duration: 150 })} />
      <IconButton icon="fit" label="Show everything" onClick={() => void flow.fitView({ duration: 300, padding: 0.14, maxZoom: 1 })} />
      {many && (
        <>
          <span className="line" />
          <IconButton icon="seam" label="Show how screens are connected" aria-pressed={allSeams} onClick={toggleSeams} />
        </>
      )}
    </div>
  )
}

function Board(): ReactElement {
  const screens = useProject((s) => s.project?.screens)
  const device = useProject((s) => s.project?.device ?? 'desktop')
  const place = useProject((s) => s.place)
  const drawing = useRuns((s) => s.drawing)
  const live = useRuns((s) => s.runs.find((r) => r.id === s.live))
  const question = waiting(live)
  const { selected, select, pointing, setPointing, allSeams, play } = useUi()
  const flow = useReactFlow()
  const zoom = useStore((s) => s.transform[2])
  const ready = useNodesInitialized()
  const [nodes, setNodes] = useState<SheetNode[]>([])
  const dragging = useRef(false)

  // What's drawn, what's being drawn, and what's planned.
  const wanted = useMemo(() => {
    const items: (Item & { name: string })[] = (screens ?? []).map((s) => ({ ...asItem(s), name: s.name }))
    const names = new Set(items.map((i) => i.name))
    const plan = [...(live?.events ?? [])].reverse().find((e) => e.type === 'plan')
    const takeOf = plan?.type === 'plan' ? items.find((i) => i.name === plan.takes_of)?.id ?? null : null
    const missed = new Set(live?.events.flatMap((e) => (e.type === 'not_drawn' ? [e.screen] : [])))
    const coming = plan?.type === 'plan' ? plan.screens.filter((n) => !missed.has(n)) : []
    for (const name of new Set([...coming, ...Object.keys(drawing)])) {
      if (names.has(name)) continue
      items.push({ id: `new:${name}`, name, device: drawing[name]?.device ?? device, height: 0, x: null, y: null, takeOf })
    }
    return items
  }, [screens, live?.events, drawing, device])
  const shape = wanted.map((i) => [i.id, i.name, i.device, i.height, i.x, i.y].join(':')).join('|')

  useEffect(() => {
    if (dragging.current) return
    const spots = arrange(wanted)
    setNodes(
      wanted.map((i) => {
        const at = spots.get(i.id) ?? { x: 0, y: 0 }
        return {
          id: i.id,
          type: 'sheet' as const,
          position: { x: at.x, y: at.y },
          data: { name: i.name, device: i.device, takeOf: i.takeOf },
          dragHandle: '.sheet-head, .cover',
        }
      }),
    )
    // Only when something is somewhere else, not at every stroke.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shape])

  // Everything stays in view when something is added, or when there's more or less room.
  const amount = nodes.length
  const width = useStore((s) => s.width)
  useEffect(() => {
    if (ready && amount && width) void flow.fitView({ duration: 350, padding: 0.14, maxZoom: 1 })
  }, [ready, amount, width, flow])

  // A screen chosen somewhere else comes into view.
  useEffect(() => {
    if (!selected) return
    const node = flow.getInternalNode(selected)
    if (!node) return
    const v = flow.getViewport()
    const box = document.querySelector('.board')?.getBoundingClientRect()
    if (!box) return
    const { x, y } = node.internals.positionAbsolute
    const [left, top] = [x * v.zoom + v.x, y * v.zoom + v.y]
    const width = (node.measured.width ?? 0) * v.zoom
    if (left + width < 60 || left > box.width - 60 || top > box.height - 60) void flow.fitView({ nodes: [{ id: selected }], duration: 350, padding: 0.2, maxZoom: 1 })
  }, [selected, flow])

  const edges = useMemo<Edge[]>(() => {
    if (!screens || (!allSeams && !selected)) return []
    return seams(screens, selected).map(([source, target]) => ({ id: `${source}-${target}`, source, target, type: 'seam', selectable: false }))
  }, [screens, allSeams, selected])

  if (question?.kind === 'directions') return <Directions text={question.text} options={question.options} />
  return (
    <main className="board" style={{ '--zoom': zoom } as React.CSSProperties}>
      <ReactFlow<SheetNode>
        nodes={nodes}
        edges={edges}
        nodeTypes={NODES}
        edgeTypes={EDGES}
        onNodesChange={(changes) => setNodes((n) => applyNodeChanges(changes.filter((c) => c.type !== 'remove'), n))}
        onNodeDragStart={() => {
          dragging.current = true
        }}
        onNodeDragStop={(_, node, moved) => {
          dragging.current = false
          const all = moved.length ? moved : [node]
          // Once one has been moved, the others stay where they are too.
          const spots = Object.fromEntries(nodes.filter((n) => !n.id.startsWith('new:')).map((n) => [n.id, [n.position.x, n.position.y] as [number, number]]))
          for (const n of all) if (!n.id.startsWith('new:')) spots[n.id] = [n.position.x, n.position.y]
          place(spots)
        }}
        onNodeClick={(_, node) => {
          if (!node.id.startsWith('new:') && !pointing) select(node.id)
        }}
        onNodeDoubleClick={(_, node) => {
          if (!node.id.startsWith('new:') && !pointing) play(node.data.name)
        }}
        onPaneClick={() => {
          select(null)
          setPointing(false)
        }}
        minZoom={0.05}
        maxZoom={2}
        panOnScroll
        zoomOnDoubleClick={false}
        nodesConnectable={false}
        deleteKeyCode={null}
        proOptions={{ hideAttribution: true }}
      />
      {!amount && <p className="board-empty">{live ? 'The first screens appear here in a moment.' : 'No screens yet. Say on the left what it should do.'}</p>}
      {pointing && <div className="point-note">Press what you want to change. Esc when you're done.</div>}
      <Tools />
    </main>
  )
}

export function Canvas(): ReactElement {
  return (
    <ReactFlowProvider>
      <Board />
    </ReactFlowProvider>
  )
}
