import type { ReactElement } from 'react'
import { useCallback, useEffect, useState } from 'react'
import { Composer } from '../agent/Composer'
import * as api from '../lib/api'
import type { Device, ProjectCard } from '../lib/api'
import { ago, count, DEVICES } from '../lib/words'
import { useLibrary } from '../store/library'
import { attempt, useUi } from '../store/ui'
import { Cloth, Thread } from '../ui/Cloth'
import { Icon, IconButton } from '../ui/Icon'
import { Logo } from '../ui/Logo'
import { Pop } from '../ui/Pop'
import { ThemeButton } from '../ui/ThemeButton'
import { LookPicker } from './LookPicker'

const EXAMPLES: { name: string; device: Device; prompt: string }[] = [
  { name: 'A savings group', device: 'phone', prompt: 'An app for a savings group of twelve friends. Each month everyone puts in the same amount and one person takes the pot. Show whose turn it is, who has paid, and remind the others.' },
  { name: 'A fabric shop', device: 'desktop', prompt: 'A web shop for printed cotton from Mozambique, sold by the metre. People browse prints, choose a length and an edge, see the bag add up, and check out.' },
  { name: 'A repair workshop', device: 'desktop', prompt: 'A tool for a small bicycle workshop: a board of repairs that move from waiting to done, a page for each bike with what happened to it, and a list of customers.' },
  { name: 'A walk with stories', device: 'phone', prompt: 'An audio guide for walking through an old town. A map with stops, a player for each story, and a list of the ones already heard.' },
  { name: 'A clinic for booking', device: 'phone', prompt: 'Booking for a neighbourhood clinic: choose what it’s about, a day and a time, get a clear confirmation, and see your coming visits.' },
]

/** What was asked for on this page, for the workspace to start with. */
export async function startProject(ask: api.Ask & { device: Device }): Promise<boolean> {
  const project = await attempt(api.projects.create(ask.device))
  if (!project) return false
  const run = await attempt(api.runs.start(project.id, ask))
  if (!run) {
    await api.projects.remove(project.id).catch(() => undefined)
    return false
  }
  window.location.hash = `#/p/${project.id}`
  return true
}

export function Home(): ReactElement {
  const [projects, setProjects] = useState<ProjectCard[] | null>(null)
  const [prompt, setPrompt] = useState('')
  const [device, setDevice] = useState<Device>('desktop')
  const [look, setLook] = useState('')
  const [directions, setDirections] = useState(true)
  const show = useUi((s) => s.show)
  const models = useLibrary((s) => s.models)

  const load = useCallback(async () => setProjects((await attempt(api.projects.list())) ?? []), [])
  useEffect(() => void load(), [load])
  useEffect(() => {
    document.title = 'OpenStitch'
  }, [])

  async function remove(card: ProjectCard) {
    if (!window.confirm(`Delete “${card.name}” and its ${count(card.screens, 'screen')}? This can't be undone.`)) return
    await attempt(api.projects.remove(card.id))
    void load()
  }

  return (
    <div className="home">
      <div className="cloth-wrap">
        <Cloth />
        <header className="home-top">
          <Logo />
          <div className="home-tools">
            <button type="button" className="btn" onClick={() => show('library', true)}>
              <Icon name="library" />
              Library
            </button>
            <IconButton icon="settings" label="Settings" onClick={() => show('settings', true)} />
            <ThemeButton />
          </div>
        </header>
        <div className="patch-wrap">
          <main className="patch stitched">
            <Thread radius={13} />
            <h1>What should it do?</h1>
            <p className="sub">Describe an app or a site. The agent designs it, stitches the screens together and tries every button. You get something you can use.</p>
            {models && !models.chosen && (
              <p className="dead-box">
                There's no model to design with yet.{' '}
                <button type="button" className="btn small" onClick={() => show('settings', true)}>
                  Add one
                </button>
              </p>
            )}
            <Composer
              value={prompt}
              onChange={setPrompt}
              autoFocus
              label="What should it do?"
              placeholder="An app where neighbours lend each other tools, with a calendar of who has what…"
              send="Design it"
              onSend={(text, pictures) => startProject({ prompt: text, pictures, device, look, directions: directions && !look, model: models?.chosen ?? '' })}
              options={
                <div className="options">
                  <div className="seg" role="group" aria-label="Made for">
                    {(Object.keys(DEVICES) as Device[]).map((d) => (
                      <button type="button" key={d} aria-pressed={device === d} onClick={() => setDevice(d)}>
                        <Icon name={d} size={16} />
                        {DEVICES[d].label}
                      </button>
                    ))}
                  </div>
                  <LookPicker value={look} onChange={setLook} />
                  {!look && (
                    <label className="check">
                      <input type="checkbox" checked={directions} onChange={(e) => setDirections(e.target.checked)} />
                      Show me three directions first
                    </label>
                  )}
                </div>
              }
            />
          </main>
        </div>
      </div>
      <div className="home-body">
        <section>
          <h2>Try one of these</h2>
          <div className="examples">
            {EXAMPLES.map((e) => (
              <button
                type="button"
                key={e.name}
                onClick={() => {
                  setPrompt(e.prompt)
                  setDevice(e.device)
                  window.scrollTo({ top: 0, behavior: 'smooth' })
                }}
              >
                {e.name}
              </button>
            ))}
          </div>
        </section>
        <section>
          <h2>Your projects</h2>
          {projects?.length === 0 && <p className="none-yet">Nothing here yet. The first one starts in the box above.</p>}
          <div className="cards">
            {projects?.map((p) => (
              <article className="card" key={p.id}>
                <a className="card-face" href={`#/p/${p.id}`} aria-label={`Open ${p.name}`} style={p.colors ? { background: p.colors['surface-alt'] ?? p.colors.surface } : undefined}>
                  {p.shots.slice(0, p.shots[0]?.device === 'phone' ? 3 : 1).map((s) => (
                    <img key={s.src} className={s.device} src={s.src.startsWith('/') ? api.url(s.src) : s.src} alt="" loading="lazy" />
                  ))}
                  {!p.shots.length && <span className="none">{p.running ? 'Being drawn' : 'Nothing drawn yet'}</span>}
                </a>
                <div className="card-row">
                  <div>
                    <b>{p.name}</b>
                    <small>
                      {p.running ? 'The agent is working' : `${count(p.screens, 'screen')} · ${ago(p.updated_at)}`}
                    </small>
                  </div>
                  <Pop button={(props) => <IconButton icon="dots" label={`More for ${p.name}`} {...props} />}>
                    {(close) => (
                      <button
                        type="button"
                        className="menu-item bad-text"
                        onClick={() => {
                          close()
                          void remove(p)
                        }}
                      >
                        <Icon name="trash" />
                        Delete
                      </button>
                    )}
                  </Pop>
                </div>
              </article>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}
