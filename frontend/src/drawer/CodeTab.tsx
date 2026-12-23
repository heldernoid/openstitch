import type { ReactElement } from 'react'
import { useEffect, useRef, useState } from 'react'
import { html } from '@codemirror/lang-html'
import { oneDark } from '@codemirror/theme-one-dark'
import { EditorView, basicSetup } from 'codemirror'
import { screens as screensApi } from '../lib/api'
import * as api from '../lib/api'
import { useProject } from '../store/project'
import { useRuns } from '../store/run'
import { attempt, useUi } from '../store/ui'
import { themeOf } from '../theme/themes'

export function CodeTab(): ReactElement {
  const project = useProject((s) => s.project)
  const editCode = useProject((s) => s.editCode)
  const refresh = useProject((s) => s.refresh)
  const selected = useUi((s) => s.selected)
  const dark = useUi((s) => themeOf(s.theme)?.dark)
  const live = useRuns((s) => s.live !== null)
  const [file, setFile] = useState(selected ?? project?.screens[0]?.id ?? '')
  const [dirty, setDirty] = useState(false)
  const [trouble, setTrouble] = useState<string[]>([])
  const host = useRef<HTMLDivElement>(null)
  const editor = useRef<EditorView | null>(null)
  const saveNow = useRef<() => void>(() => undefined)

  useEffect(() => {
    if (selected) setFile(selected)
  }, [selected])

  const screen = project?.screens.find((s) => s.id === file)
  const part = file.startsWith('part:') ? file.slice(5) : null
  const version = screen?.updated_at ?? (part && project?.parts[part])
  const id = project?.id

  useEffect(() => {
    if (!host.current || !id || !file) return
    let gone = false
    async function read() {
      const text = part ? (useProject.getState().project?.parts[part] ?? '') : ((await attempt(screensApi.get(id ?? '', file)))?.short ?? '')
      if (gone || !host.current) return
      editor.current?.destroy()
      setDirty(false)
      editor.current = new EditorView({
        doc: text,
        parent: host.current,
        extensions: [
          basicSetup,
          html(),
          EditorView.lineWrapping,
          EditorView.updateListener.of((u) => u.docChanged && setDirty(true)),
          EditorView.domEventHandlers({
            keydown: (e) => {
              if (e.key !== 's' || !(e.ctrlKey || e.metaKey)) return false
              e.preventDefault()
              saveNow.current()
              return true
            },
          }),
          ...(dark ? [oneDark] : []),
        ],
      })
    }
    void read()
    return () => {
      gone = true
    }
  }, [id, file, part, version, dark])
  useEffect(() => () => editor.current?.destroy(), [])

  async function save() {
    const code = editor.current?.state.doc.toString()
    if (code === undefined || !project) return
    if (part) {
      const next = await attempt(api.projects.part(project.id, part, code))
      setTrouble(next?.trouble ?? [])
      await refresh()
    } else if (screen) setTrouble((await editCode(screen, code)) ?? [])
    setDirty(false)
  }
  saveNow.current = () => void save()

  if (!project?.screens.length) return <p className="hint" style={{ padding: 16 }}>There's no code yet.</p>
  return (
    <div className="code-side">
      <div className="code-bar">
        <select className="select" aria-label="Which code" value={file} onChange={(e) => setFile(e.target.value)}>
          {project.screens.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
          {Object.keys(project.parts).length > 0 && (
            <optgroup label="Shared by all screens">
              {Object.keys(project.parts).map((p) => (
                <option key={p} value={`part:${p}`}>
                  {p}
                </option>
              ))}
            </optgroup>
          )}
        </select>
        <button type="button" className="btn small main" disabled={!dirty || live} onClick={() => void save()}>
          Keep
        </button>
      </div>
      <div className="cm-host" ref={host} />
      <p className="code-note">
        {trouble.length ? trouble.join(' ') : 'Kit pieces are in their short form. The colours, fonts and everything in the head come from the design.'}
      </p>
    </div>
  )
}
