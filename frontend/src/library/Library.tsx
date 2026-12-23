import type { ReactElement } from 'react'
import { useEffect, useRef, useState } from 'react'
import { library } from '../lib/api'
import type { Block } from '../lib/api'
import { DEVICES } from '../lib/words'
import { useLibrary } from '../store/library'
import { useProject } from '../store/project'
import { attempt, useUi } from '../store/ui'
import { Modal } from '../ui/Modal'

/** Everything the agent builds with, in every look. */
export function Library(): ReactElement {
  const show = useUi((s) => s.show)
  const setDraft = useUi((s) => s.setDraft)
  const inProject = useProject((s) => s.project !== null)
  const { looks, loadLooks } = useLibrary()
  const [blocks, setBlocks] = useState<Block[]>([])
  const [name, setName] = useState('')
  const [look, setLook] = useState('')
  const frame = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(700)

  useEffect(() => {
    void loadLooks()
    void attempt(library.blocks()).then((b) => {
      setBlocks(b ?? [])
      setName(b?.find((x) => x.name === 'hero-split')?.name ?? b?.[0]?.name ?? '')
    })
  }, [loadLooks])
  useEffect(() => {
    if (!frame.current) return
    const watch = new ResizeObserver(([e]) => setWidth(e.contentRect.width))
    watch.observe(frame.current)
    return () => watch.disconnect()
  }, [])

  const block = blocks.find((b) => b.name === name)
  const phone = block?.device === 'phone'
  const size = phone ? DEVICES.phone : DEVICES.desktop
  const scale = phone ? 0.75 : Math.min(1, width / size.width)
  const groups = [...new Set(blocks.map((b) => b.group))]
  return (
    <Modal title="Library" wide={1280} onClose={() => show('library', false)}>
      <div className="library">
        <div className="library-list">
          {groups.map((g) => (
            <div key={g}>
              <h3>{g}</h3>
              {blocks
                .filter((b) => b.group === g)
                .map((b) => (
                  <button type="button" key={b.name} aria-current={b.name === name} onClick={() => setName(b.name)}>
                    {b.name.replace(/^phone-/, '').replace(/-/g, ' ')}
                  </button>
                ))}
            </div>
          ))}
        </div>
        <div className="library-view">
          <div className="code-bar" style={{ padding: 0, border: 0 }}>
            <p style={{ marginInlineEnd: 'auto' }}>{block?.use}</p>
            {inProject && block && (
              <button
                type="button"
                className="btn small"
                onClick={() => {
                  setDraft(`Use the block “${block.name}” `)
                  show('library', false)
                }}
              >
                Ask for this one
              </button>
            )}
            <select className="select" style={{ marginInlineEnd: 0 }} aria-label="In which look" value={look} onChange={(e) => setLook(e.target.value)}>
              <option value="">Plain look</option>
              {looks.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
          </div>
          <div className="frame" ref={frame}>
            {name && (
              <iframe
                title={name}
                sandbox="allow-scripts"
                src={library.blockUrl(name, look)}
                style={{ width: size.width, height: `${100 / scale}%`, transform: `scale(${scale}) translateX(-50%)` }}
              />
            )}
          </div>
        </div>
      </div>
    </Modal>
  )
}
