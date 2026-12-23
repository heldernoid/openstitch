import type { ReactElement } from 'react'
import { useState } from 'react'
import { projects } from '../lib/api'
import { useProject } from '../store/project'
import { attempt, useUi } from '../store/ui'
import { Icon } from '../ui/Icon'
import { Pop } from '../ui/Pop'

export function ExportMenu(): ReactElement | null {
  const project = useProject((s) => s.project)
  const [packing, setPacking] = useState(false)
  if (!project?.screens.length) return null
  const { id, name } = project

  async function pack() {
    setPacking(true)
    const made = await attempt(projects.pack(id))
    setPacking(false)
    if (!made) return
    const link = document.createElement('a')
    link.href = URL.createObjectURL(made.file)
    link.download = `${name.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '') || 'app'}.html`
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 60_000)
    const toast = useUi.getState().toast
    if (made.missing) toast(`${name} is saved. It still needs a connection for ${made.missing}.`)
    else toast(`${name} is saved as one file. Open it anywhere, even offline.`)
  }

  return (
    <Pop
      button={(props) => (
        <button type="button" className="btn small" aria-label="Export" {...props} disabled={packing}>
          <Icon name="download" size={16} />
          {packing ? 'Packing' : 'Export'}
        </button>
      )}
    >
      {(close) => (
        <div style={{ width: 300 }}>
          <button
            type="button"
            className="menu-item"
            onClick={() => {
              close()
              void pack()
            }}
          >
            <Icon name="file" />
            <span>
              <b>One file that works</b>
              <small>All screens, photos and fonts in a single HTML file. Opens in any browser, also offline.</small>
            </span>
          </button>
          <a className="menu-item" href={projects.filesUrl(id)} download onClick={close}>
            <Icon name="zip" />
            <span>
              <b>Separate files</b>
              <small>A page for each screen, the design as CSS, JSON and DESIGN.md.</small>
            </span>
          </a>
        </div>
      )}
    </Pop>
  )
}
