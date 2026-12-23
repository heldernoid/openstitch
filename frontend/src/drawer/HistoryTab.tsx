import type { ReactElement } from 'react'
import { useEffect, useState } from 'react'
import { screens as screensApi } from '../lib/api'
import type { Version } from '../lib/api'
import { ago } from '../lib/words'
import { useProject } from '../store/project'
import { useUi } from '../store/ui'

export function HistoryTab(): ReactElement {
  const history = useProject((s) => s.history)
  const project = useProject((s) => s.project)
  const bringBack = useProject((s) => s.bringBack)
  const selected = useUi((s) => s.selected)
  const screen = project?.screens.find((s) => s.id === selected)
  const [versions, setVersions] = useState<Version[]>([])

  useEffect(() => {
    if (!project?.id || !screen?.id) return setVersions([])
    let gone = false
    void screensApi.versions(project.id, screen.id).then(
      (v) => !gone && setVersions(v),
      () => undefined,
    )
    return () => {
      gone = true
    }
  }, [project?.id, screen?.id, screen?.updated_at])

  return (
    <>
      {screen && versions.length > 1 && (
        <div>
          <h3>Earlier versions of {screen.name}</h3>
          <ul style={{ marginTop: 8 }}>
            {versions.slice(1, 12).map((v) => (
              <li className="version" key={v.id}>
                <div>
                  {v.note || 'Drawn'} <small>{ago(v.created_at)}</small>
                </div>
                <button type="button" className="btn small" onClick={() => void bringBack(screen.id, v.id)}>
                  Bring back
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div>
        <h3>Everything that changed</h3>
        {history.changes.length === 0 && <p className="hint">Nothing yet.</p>}
        <ol style={{ marginTop: 10 }}>
          {history.changes.map((c) => (
            <li className={`change ${c.author === 'you' ? 'you' : ''} ${c.undone ? 'undone' : ''}`} key={c.id}>
              {c.what}
              <small>
                {c.author === 'you' ? 'You' : 'The agent'}, {ago(c.created_at)}
              </small>
            </li>
          ))}
        </ol>
      </div>
    </>
  )
}
