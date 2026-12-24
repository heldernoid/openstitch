import type { ReactElement } from 'react'
import { useEffect, useState } from 'react'
import * as api from '../lib/api'
import type { Starter } from '../lib/api'
import { count } from '../lib/words'
import { attempt } from '../store/ui'

/** Finished projects to open as your own. They need no model, so they also show what this can do. */
export function Starters(): ReactElement | null {
  const [starters, setStarters] = useState<Starter[]>([])
  const [opening, setOpening] = useState('')
  useEffect(() => {
    void attempt(api.starters.list()).then((all) => setStarters(all ?? []))
  }, [])

  async function open(starter: Starter) {
    setOpening(starter.id)
    const project = await attempt(api.starters.open(starter.id))
    setOpening('')
    if (project) window.location.hash = `#/p/${project.id}`
  }

  if (!starters.length) return null
  return (
    <section>
      <h2>Start from something finished</h2>
      <p>Drawn by the agent, tidied by hand. Open one and it’s yours to use, change and export.</p>
      <div className="starters">
        {starters.map((s) => (
          <button type="button" key={s.id} className="starter" disabled={Boolean(opening)} onClick={() => void open(s)}>
            <span className={`starter-face ${s.device}`} style={{ background: s.colors['surface-alt'] }}>
              {s.shots.map((src) => (
                <img key={src} src={api.url(src)} alt="" loading="lazy" />
              ))}
            </span>
            <b>{s.name}</b>
            <span>{opening === s.id ? 'Opening' : s.about}</span>
            <small>
              {count(s.screens, 'screen')}, {s.device}
            </small>
          </button>
        ))}
      </div>
    </section>
  )
}
