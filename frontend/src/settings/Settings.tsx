import type { ReactElement } from 'react'
import { useCallback, useEffect, useState } from 'react'
import { settings as api, socketUrl } from '../lib/api'
import type { Guide, Rule, Server } from '../lib/api'
import { count } from '../lib/words'
import { useLibrary } from '../store/library'
import { useProject } from '../store/project'
import { attempt, useUi } from '../store/ui'
import { Icon, IconButton } from '../ui/Icon'
import { Modal } from '../ui/Modal'

const PROVIDERS: [string, string, string][] = [
  ['openrouter', 'OpenRouter', 'Hundreds of models with one key'],
  ['anthropic', 'Anthropic', 'Claude'],
  ['openai', 'OpenAI', 'GPT'],
  ['gemini', 'Google', 'Gemini'],
]

function Key({ provider, name, about, kept, onKept }: { provider: string; name: string; about: string; kept: string; onKept: () => void }): ReactElement {
  const [key, setKey] = useState('')
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  async function keep() {
    setBusy(true)
    const told = await attempt(api.checkKey(provider, key.trim()))
    if (told?.ok) {
      await attempt(api.set(`${provider}_api_key`, key.trim()))
      setKey('')
      setSaid({ ok: true, text: 'Works.' })
      onKept()
    } else if (told) setSaid({ ok: false, text: told.error ?? "That key doesn't work." })
    setBusy(false)
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        void keep()
      }}
    >
      <div className="key-row">
        <label htmlFor={`key-${provider}`}>
          <b>{name}</b>
        </label>
        <input id={`key-${provider}`} type="password" autoComplete="off" className="field" placeholder={kept ? `Kept: ${kept}` : 'Paste a key'} value={key} onChange={(e) => setKey(e.target.value)} />
        {key || !kept ? (
          <button className="btn small" disabled={!key.trim() || busy}>
            {busy ? 'Checking' : 'Keep'}
          </button>
        ) : (
          <button
            type="button"
            className="btn small bare danger"
            onClick={() => {
              setSaid(null)
              void attempt(api.set(`${provider}_api_key`, '')).then(onKept)
            }}
          >
            Forget
          </button>
        )}
      </div>
      <p className={said ? (said.ok ? 'good-text' : 'bad-text') : 'hint'}>{said?.text ?? about}</p>
    </form>
  )
}

function OllamaAddress({ server, onDone }: { server: Server; onDone: (changed: boolean) => void }): ReactElement {
  const [address, setAddress] = useState(server.url)
  const [wrong, setWrong] = useState('')
  const [busy, setBusy] = useState(false)
  async function move(to: string) {
    setBusy(true)
    const told = await attempt(api.moveOllama(to))
    setBusy(false)
    if (told?.ok) onDone(true)
    else if (told) setWrong(told.error)
  }
  return (
    <form
      className="server-form"
      onSubmit={(e) => {
        e.preventDefault()
        void move(address)
      }}
    >
      <input className="field" aria-label="Address of Ollama" autoFocus spellCheck={false} value={address} onChange={(e) => setAddress(e.target.value)} />
      <button className="btn small" disabled={!address.trim() || busy}>
        {busy ? 'Looking' : 'Keep'}
      </button>
      <button type="button" className="btn small bare" disabled={busy} onClick={() => void move('')}>
        Use the usual one
      </button>
      <button type="button" className="btn small bare" onClick={() => onDone(false)}>
        Cancel
      </button>
      {wrong && (
        <p className="bad-text" role="alert">
          {wrong}
        </p>
      )}
    </form>
  )
}

function Servers(): ReactElement {
  const loadModels = useLibrary((s) => s.loadModels)
  const [servers, setServers] = useState<Server[] | null>(null)
  const [moving, setMoving] = useState(false)
  const [address, setAddress] = useState('')
  const [key, setKey] = useState('')
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const load = useCallback(async () => setServers((await attempt(api.servers())) ?? []), [])
  useEffect(() => void load(), [load])
  const changed = () => {
    void load()
    void loadModels()
  }

  async function add() {
    setBusy(true)
    const told = await attempt(api.addServer(address, key))
    setBusy(false)
    if (!told) return
    if (!told.ok) return setSaid({ ok: false, text: told.error })
    setSaid({ ok: true, text: `Found ${told.server.name}, with ${count(told.server.models, 'model')}.` })
    setAddress('')
    setKey('')
    changed()
  }

  return (
    <div>
      <h3>On your own computers</h3>
      <p className="hint">Your designs stay with you and it costs nothing. Small models build from finished parts, so even they do well.</p>
      <div className="servers">
        {servers?.map((s) => (
          <div className="list-row" key={s.id}>
            <div>
              <b>{s.name}</b>
              {s.id === 'ollama' && moving ? (
                <OllamaAddress
                  server={s}
                  onDone={(moved) => {
                    setMoving(false)
                    if (moved) changed()
                  }}
                />
              ) : (
                <p className="hint">
                  {s.url}
                  {s.models > 0 && ` · ${count(s.models, 'model')}`}
                </p>
              )}
              {s.note && <p className="warn-text">{s.note}</p>}
            </div>
            {s.id !== 'ollama' && <IconButton icon="trash" label={`Remove ${s.name}`} onClick={() => void attempt(api.removeServer(s.id)).then(changed)} />}
            {s.id === 'ollama' && !moving && (
              <button type="button" className="btn small" aria-label="Change the address of Ollama" onClick={() => setMoving(true)}>
                Change
              </button>
            )}
          </div>
        ))}
      </div>
      <form
        className="server-form"
        onSubmit={(e) => {
          e.preventDefault()
          void add()
        }}
      >
        <label className="label">
          Add another server
          <input className="field" placeholder="http://192.168.1.20:8080" spellCheck={false} value={address} onChange={(e) => setAddress(e.target.value)} />
        </label>
        <label className="label">
          Key, only if it asks
          <input className="field" type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} />
        </label>
        <button className="btn small" disabled={!address.trim() || busy}>
          {busy ? 'Looking' : 'Add'}
        </button>
        <p className={said ? (said.ok ? 'good-text' : 'bad-text') : 'hint'} role="status">
          {said?.text ?? 'Another Ollama, llama.cpp, LM Studio, vLLM, or anything that speaks like OpenAI.'}
        </p>
      </form>
    </div>
  )
}

function Pull(): ReactElement {
  const load = useLibrary((s) => s.loadModels)
  const [name, setName] = useState('')
  const [state, setState] = useState<{ text: string; part: number; bad?: boolean } | null>(null)
  function pull() {
    const socket = new WebSocket(socketUrl('/api/ws/models/pull'))
    let over = false
    setState({ text: 'Starting', part: 0 })
    socket.onopen = () => socket.send(JSON.stringify({ model: name.trim() }))
    socket.onmessage = (message: MessageEvent<string>) => {
      const told = JSON.parse(message.data) as { type: string; status?: string; total?: number; completed?: number; message?: string; error?: string }
      if (told.type === 'done') {
        over = true
        setState({ text: `${name} is here.`, part: 1 })
        void load()
      } else if (told.type === 'error' || told.error) {
        over = true
        setState({ text: told.message ?? told.error ?? "That didn't work.", part: 0, bad: true })
      } else setState((s) => ({ text: told.status ?? 'Downloading', part: told.total ? (told.completed ?? 0) / told.total : (s?.part ?? 0) }))
    }
    socket.onclose = () => !over && setState({ text: 'The connection broke. Try again, it goes on where it stopped.', part: 0, bad: true })
  }
  return (
    <div>
      <h3>Download a model with Ollama</h3>
      <form
        className="key-row"
        style={{ gridTemplateColumns: '1fr auto' }}
        onSubmit={(e) => {
          e.preventDefault()
          pull()
        }}
      >
        <input className="field" aria-label="Model to download" placeholder="qwen3.5:4b" value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn small" disabled={!name.trim() || Boolean(state && !state.bad && state.part < 1)}>
          Download
        </button>
      </form>
      {state && (
        <>
          <p className={state.bad ? 'bad-text' : 'hint'}>{state.text}</p>
          {!state.bad && (
            <div className="bar">
              <i style={{ width: `${Math.round(state.part * 100)}%` }} />
            </div>
          )}
        </>
      )}
    </div>
  )
}

function ModelsPage({ kept, reload }: { kept: Record<string, string>; reload: () => void }): ReactElement {
  const load = useLibrary((s) => s.loadModels)
  return (
    <>
      <div>
        <h3>In the cloud</h3>
        <p className="hint">Keys stay on this computer, in OpenStitch's own database.</p>
        {PROVIDERS.map(([id, name, about]) => (
          <Key
            key={id}
            provider={id}
            name={name}
            about={about}
            kept={kept[`${id}_api_key`] ?? ''}
            onKept={() => {
              reload()
              void load()
            }}
          />
        ))}
      </div>
      <Servers />
      <Pull />
    </>
  )
}

function AgentPage({ kept, reload }: { kept: Record<string, string>; reload: () => void }): ReactElement {
  const [limit, setLimit] = useState(kept.spend_limit ?? '2')
  const way = kept.agent_way ?? 'auto'
  const set = (key: string, value: string) => void attempt(api.set(key, value)).then(reload)
  return (
    <>
      <div>
        <label className="label" style={{ maxWidth: 240 }}>
          Ask me before spending more than, in dollars
          <input className="field" type="number" min={0} step={0.5} value={limit} onChange={(e) => setLimit(e.target.value)} onBlur={() => set('spend_limit', limit || '2')} />
        </label>
        <p className="hint" style={{ marginTop: 6 }}>
          For one request. A whole app usually costs from under a cent to about a dollar, depending on the model.
        </p>
      </div>
      <div>
        <h3>How much help the model gets</h3>
        <div className="seg" role="group" aria-label="How much help the model gets" style={{ margin: '8px 0 6px', maxWidth: 420 }}>
          {[
            ['auto', 'What suits it'],
            ['free', 'Let it draw'],
            ['guided', 'Lead it'],
          ].map(([value, name]) => (
            <button type="button" key={value} aria-pressed={way === value} onClick={() => set('agent_way', value)}>
              {name}
            </button>
          ))}
        </div>
        <p className="hint">Strong models draw freely. Small ones are led step by step and build from the kit.</p>
      </div>
    </>
  )
}

function RulesPage(): ReactElement {
  const project = useProject((s) => s.project)
  const [rules, setRules] = useState<Rule[]>([])
  const [text, setText] = useState('')
  const load = useCallback(async () => setRules((await attempt(api.rules(project?.id))) ?? []), [project?.id])
  useEffect(() => void load(), [load])
  return (
    <div>
      <h3>Rules it always keeps to</h3>
      <p className="hint">Like “Prices always include VAT” or “Never use photos of people”. When you correct the agent, it offers to remember that here.</p>
      <form
        className="key-row"
        style={{ gridTemplateColumns: '1fr auto' }}
        onSubmit={(e) => {
          e.preventDefault()
          void attempt(api.addRule(text.trim(), null)).then(() => {
            setText('')
            void load()
          })
        }}
      >
        <input className="field" aria-label="A new rule" value={text} onChange={(e) => setText(e.target.value)} />
        <button className="btn small" disabled={!text.trim()}>
          Add
        </button>
      </form>
      {rules.map((r) => (
        <div className="list-row" key={r.id}>
          <div>
            {r.text}
            {r.project_id && <p className="hint">Only in {project?.id === r.project_id ? project.name : 'one project'}</p>}
          </div>
          <IconButton icon="trash" label="Remove this rule" onClick={() => void attempt(api.removeRule(r.id)).then(load)} />
        </div>
      ))}
    </div>
  )
}

function GuidesPage(): ReactElement {
  const [guides, setGuides] = useState<Guide[]>([])
  const [making, setMaking] = useState<{ name: string; description: string; instructions: string } | null>(null)
  const load = useCallback(async () => setGuides((await attempt(api.guides())) ?? []), [])
  useEffect(() => void load(), [load])
  if (making) {
    return (
      <form
        style={{ display: 'grid', gap: 14 }}
        onSubmit={(e) => {
          e.preventDefault()
          void attempt(api.addGuide(making)).then((made) => {
            if (!made) return
            setMaking(null)
            void load()
          })
        }}
      >
        <label className="label">
          Name
          <input className="field" required autoFocus value={making.name} onChange={(e) => setMaking({ ...making, name: e.target.value })} />
        </label>
        <label className="label">
          When should the agent read it?
          <input className="field" required placeholder="When a screen has a price calculator" value={making.description} onChange={(e) => setMaking({ ...making, description: e.target.value })} />
        </label>
        <label className="label">
          What should it know?
          <textarea className="field" rows={10} required value={making.instructions} onChange={(e) => setMaking({ ...making, instructions: e.target.value })} />
        </label>
        <div className="modal-foot" style={{ marginTop: 0 }}>
          <button type="button" className="btn" onClick={() => setMaking(null)}>
            Cancel
          </button>
          <button className="btn main">Keep it</button>
        </div>
      </form>
    )
  }
  return (
    <div>
      <h3>What it can look up</h3>
      <p className="hint" style={{ marginBottom: 12 }}>
        The agent reads a guide when the work calls for it. Turn off what you don't want, or write your own.
      </p>
      <button type="button" className="btn small" style={{ marginBottom: 12 }} onClick={() => setMaking({ name: '', description: '', instructions: '' })}>
        <Icon name="plus" size={16} />
        Write a guide
      </button>
      {guides.map((g) => (
        <div className="list-row" key={g.id}>
          <div>
            <b>{g.name}</b>
            <p className="hint">{g.description}</p>
          </div>
          {!g.id.startsWith('skill-') && <IconButton icon="trash" label={`Remove ${g.name}`} onClick={() => void attempt(api.removeGuide(g.id)).then(load)} />}
          <button
            type="button"
            role="switch"
            className="switch"
            aria-checked={g.is_active}
            aria-label={g.name}
            onClick={() => {
              setGuides(guides.map((x) => (x.id === g.id ? { ...x, is_active: !g.is_active } : x)))
              void attempt(api.changeGuide(g.id, { is_active: !g.is_active }))
            }}
          />
        </div>
      ))}
    </div>
  )
}

const PAGES = [
  ['models', 'Models'],
  ['agent', 'The agent'],
  ['rules', 'Your rules'],
  ['guides', 'Guides'],
] as const

export function Settings(): ReactElement {
  const show = useUi((s) => s.show)
  const [page, setPage] = useState<(typeof PAGES)[number][0]>('models')
  const [kept, setKept] = useState<Record<string, string> | null>(null)
  const reload = useCallback(() => void attempt(api.get()).then((s) => s && setKept(s)), [])
  useEffect(reload, [reload])
  return (
    <Modal title="Settings" wide={820} onClose={() => show('settings', false)}>
      <div className="settings">
        <nav aria-label="Settings">
          {PAGES.map(([id, name]) => (
            <button type="button" key={id} aria-current={page === id} onClick={() => setPage(id)}>
              {name}
            </button>
          ))}
        </nav>
        <div className="settings-page">
          {page === 'models' && kept && <ModelsPage kept={kept} reload={reload} />}
          {page === 'agent' && kept && <AgentPage kept={kept} reload={reload} />}
          {page === 'rules' && <RulesPage />}
          {page === 'guides' && <GuidesPage />}
        </div>
      </div>
    </Modal>
  )
}
