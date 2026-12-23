import type { ReactElement } from 'react'
import { useEffect, useState } from 'react'
import { Panel } from './agent/Panel'
import { Canvas } from './canvas/Canvas'
import { Drawer } from './drawer/Drawer'
import { money } from './lib/words'
import { ExportMenu } from './play/ExportMenu'
import { Play } from './play/Play'
import { useProject } from './store/project'
import { useRuns } from './store/run'
import { useUi } from './store/ui'
import { Mark } from './ui/Cloth'
import { Icon, IconButton } from './ui/Icon'
import { ThemePicker } from './theme/ThemePicker'

function Top(): ReactElement {
  const project = useProject((s) => s.project)
  const rename = useProject((s) => s.rename)
  const { play, playing, tab, open, show, selected } = useUi()
  const [name, setName] = useState(project?.name ?? '')
  useEffect(() => setName(project?.name ?? ''), [project?.name])
  const from = project?.screens.find((s) => s.id === selected && !s.take_of) ?? project?.screens.find((s) => !s.take_of)
  return (
    <header className="top">
      <a className="icon-btn" href="#/" aria-label="All projects" title="All projects">
        <Mark />
      </a>
      <input
        className="name"
        aria-label="Name of the project"
        value={name}
        onChange={(e) => setName(e.target.value)}
        onBlur={() => (name.trim() && name !== project?.name ? void rename(name.trim()) : setName(project?.name ?? ''))}
        onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
      />
      <span className="spent" title="What the models cost for this project">
        {money(project?.spent ?? 0)}
      </span>
      <span className="room" />
      <IconButton icon="library" className="hide-small" label="Library" onClick={() => show('library', true)} />
      <IconButton icon="settings" label="Settings" onClick={() => show('settings', true)} />
      <ThemePicker />
      <span className="line hide-small" />
      <button type="button" className="btn small bare" aria-label="Change it by hand" aria-pressed={tab !== null} onClick={() => open(tab ? null : 'design')}>
        <Icon name="pen" size={16} />
        By hand
      </button>
      <ExportMenu />
      {from && (
        <button type="button" className="btn small main" aria-label="Use it" onClick={() => play(selected ? from.name : (project?.first ?? from.name))} disabled={playing !== null}>
          <Icon name="play" size={14} />
          Use it
        </button>
      )}
    </header>
  )
}

export function Workspace({ id }: { id: string }): ReactElement | null {
  const project = useProject((s) => s.project)
  const playing = useUi((s) => s.playing)

  useEffect(() => {
    let gone = false
    void useProject
      .getState()
      .load(id)
      .then((found) => {
        if (gone) return
        if (found) void useRuns.getState().load(id)
        else window.location.hash = '#/'
      })
    return () => {
      gone = true
      useRuns.getState().close()
      useProject.getState().close()
      useUi.getState().leave()
    }
  }, [id])
  useEffect(() => {
    if (project) document.title = `${project.name} · OpenStitch`
  }, [project])

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const at = e.target instanceof Element ? e.target : null
      const typing = at?.closest('input, textarea, select, .cm-editor, dialog')
      const ui = useUi.getState()
      if (e.key === 'Escape' && !at?.closest('.cm-editor, dialog') && !ui.playing) {
        if (ui.pointed) ui.unpoint()
        else if (ui.pointing) ui.setPointing(false)
        else ui.select(null)
      }
      if (typing || ui.playing) return
      if (!e.ctrlKey && !e.metaKey && !e.altKey) {
        const { project: now } = useProject.getState()
        const from = now?.screens.find((x) => x.id === ui.selected && !x.take_of)?.name ?? now?.first
        if (e.key === 'p' && from) ui.play(from)
        if (e.key === 'v' && now?.screens.length) ui.setPointing(!ui.pointing)
        if (e.key === 'g') {
          e.preventDefault()
          document.querySelector<HTMLTextAreaElement>('.panel textarea')?.focus()
        }
      }
      if (e.key.toLowerCase() === 'z' && (e.ctrlKey || e.metaKey) && !useRuns.getState().live) {
        e.preventDefault()
        void useProject.getState().undo(e.shiftKey)
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])

  if (!project || project.id !== id) return null
  return (
    <div className="work">
      <Top />
      <Panel />
      <Canvas />
      <Drawer />
      {playing && <Play start={playing} />}
    </div>
  )
}
