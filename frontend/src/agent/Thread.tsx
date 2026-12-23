import type { ReactElement } from 'react'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { fileUrl, settings, shotUrl } from '../lib/api'
import type { Device, Run, RunEvent } from '../lib/api'
import { ago, count, money } from '../lib/words'
import { useProject } from '../store/project'
import { useRuns } from '../store/run'
import { attempt, useUi } from '../store/ui'
import { Icon } from '../ui/Icon'
import { Modal } from '../ui/Modal'

/** **Bold** is the one mark models use in plain sentences. */
function Words({ text }: { text: string }): ReactElement {
  return <p>{text.split(/\*\*(.+?)\*\*/g).map((t, i) => (i % 2 ? <b key={i}>{t}</b> : t.replace(/`/g, '')))}</p>
}

type Of<T extends RunEvent['type']> = Extract<RunEvent, { type: T }>

function send(text: string) {
  const { live, say, start } = useRuns.getState()
  const { selected } = useUi.getState()
  const screen = useProject.getState().project?.screens.find((s) => s.id === selected)?.name
  void (live ? say(text) : start({ prompt: text, screen }))
}

function Shot({ id, name, shot, device }: { id: string; name: string; shot: string; device: Device }): ReactElement {
  const select = useUi((s) => s.select)
  return (
    <button type="button" className={`shot ${device}`} title={`Go to ${name}`} onClick={() => select(id)}>
      <img src={shotUrl(shot)} alt={name} loading="lazy" />
    </button>
  )
}

function Compared({ event }: { event: Of<'fixed'> | Of<'edited'> }): ReactElement {
  const [open, setOpen] = useState(false)
  const what = event.type === 'fixed' ? event.what : [event.note]
  const same = !event.before || event.before === event.after
  return (
    <>
      <p>
        <b>{event.screen}:</b> {event.type === 'fixed' ? `${count(event.what.length, 'thing')} put right` : event.note}
      </p>
      {event.type === 'fixed' && (
        <details>
          <summary>
            <Icon name="right" size={14} /> What was wrong
          </summary>
          <ul>
            {what.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </details>
      )}
      {!same && (
        <button type="button" className="shots" onClick={() => setOpen(true)} aria-label="Compare before and after">
          <span className="shot">
            <img src={shotUrl(event.before)} alt="Before" loading="lazy" />
          </span>
          <span className="shot">
            <img src={shotUrl(event.after)} alt="After" loading="lazy" />
          </span>
        </button>
      )}
      {open && (
        <Modal title={event.screen} wide={1200} onClose={() => setOpen(false)}>
          <div className="compare">
            <figure>
              <figcaption>Before</figcaption>
              <img src={shotUrl(event.before)} alt="Before" />
            </figure>
            <figure>
              <figcaption>After</figcaption>
              <img src={shotUrl(event.after)} alt="After" />
            </figure>
          </div>
        </Modal>
      )}
    </>
  )
}

function RuleOffer({ text }: { text: string }): ReactElement {
  const project = useProject((s) => s.project?.id ?? null)
  const [kept, setKept] = useState(false)
  async function keep(where: string | null) {
    if (await attempt(settings.addRule(text, where))) setKept(true)
  }
  return (
    <>
      <p>Shall I remember this? “{text}”</p>
      {kept ? (
        <p className="small">I'll keep to it.</p>
      ) : (
        <div className="asks">
          <button type="button" className="ask-chip" onClick={() => void keep(project)}>
            Here
          </button>
          <button type="button" className="ask-chip" onClick={() => void keep(null)}>
            In all projects
          </button>
        </div>
      )}
    </>
  )
}

function Question({ event, open }: { event: Of<'question'>; open: boolean }): ReactElement {
  const say = useRuns((s) => s.say)
  return (
    <>
      <p>{event.text}</p>
      {open && event.kind !== 'directions' && (
        <div className="asks">
          {event.options.map((o, i) => (
            <button type="button" className="ask-chip" key={o.name} onClick={() => void say('', i)}>
              {o.name}
            </button>
          ))}
        </div>
      )}
    </>
  )
}

function Done({ event, live }: { event: Of<'done'>; live: boolean }): ReactElement {
  const dead = event.dead ?? []
  return (
    <>
      <Words text={event.text} />
      {dead.length > 0 && (
        <div className="dead-box">
          <p>
            {count(dead.length, 'button')} still {dead.length === 1 ? 'does' : 'do'} nothing: {dead.slice(0, 4).map((d) => `“${d.label}”`).join(', ')}
            {dead.length > 4 ? ' and more' : ''}.
          </p>
          <div className="asks">
            <button type="button" className="ask-chip" disabled={live} onClick={() => send(`Make these work: ${dead.map((d) => `“${d.label}” on ${d.screen}`).join(', ')}.`)}>
              Make them work
            </button>
          </div>
        </div>
      )}
      {event.guesses.map((g) => (
        <div className="guess" key={g.guess}>
          <p>I guessed: {g.guess}</p>
          <div className="asks">
            {g.instead.map((other) => (
              <button type="button" className="ask-chip" key={other} disabled={live} onClick={() => send(other)}>
                {other}
              </button>
            ))}
          </div>
        </div>
      ))}
      {event.next.length > 0 && (
        <div className="guess">
          <p>What next?</p>
          <div className="asks">
            {event.next.map((n) => (
              <button type="button" className="ask-chip" key={n} disabled={live} onClick={() => send(n)}>
                {n}
              </button>
            ))}
          </div>
        </div>
      )}
    </>
  )
}

function Bit({ event, live, open }: { event: RunEvent; live: boolean; open: boolean }): ReactElement | null {
  switch (event.type) {
    case 'said':
      return <Words text={event.text} />
    case 'design':
      return (
        <>
          <p>
            <b>{event.name}.</b> {event.idea}
          </p>
          <div className="palette" aria-hidden="true">
            {['background', 'surface-alt', 'primary', 'accent', 'on-background'].map((k) => (
              <i key={k} style={{ background: event.colors[k] }} />
            ))}
          </div>
          <p className="small">
            {event.fonts.headline} and {event.fonts.body}
          </p>
        </>
      )
    case 'plan':
      return <p>{event.takes_of ? `Drawing ${count(event.screens.length, 'take')} of ${event.takes_of}` : `Drawing ${event.screens.join(', ')}`}</p>
    case 'fixed':
    case 'edited':
      return <Compared event={event} />
    case 'stitched':
      return (
        <p>
          <b>{event.screen}:</b> stitched {event.what.map((w) => `“${w}”`).join(', ')}
        </p>
      )
    case 'tried':
      return (
        <details>
          <summary>
            <Icon name="right" size={14} /> Tried it out, {count(event.steps.length, 'step')}
          </summary>
          <ul>
            {event.steps.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </details>
      )
    case 'looked':
      return (
        <p className="small">
          Looked at {event.screens.join(', ')}
          {event.device === 'own size' ? '' : ` on a ${event.device}`}
          {event.problems.length ? `. ${event.problems.join('. ')}.` : ''}
        </p>
      )
    case 'renamed':
      return (
        <p>
          {event.before} is now {event.screen}
        </p>
      )
    case 'removed':
      return <p>Took {event.screen} away</p>
    case 'rule':
      return <RuleOffer text={event.text} />
    case 'question':
      return <Question event={event} open={open} />
    case 'done':
      return <Done event={event} live={live} />
    case 'stopped':
      return <p className="small">Stopped. What was drawn is kept.</p>
    case 'failed':
      return <p className="bad-text">{event.text}</p>
    default:
      return null
  }
}

const SILENT = new Set<RunEvent['type']>(['model', 'doing', 'ink', 'part', 'drawing', 'finished'])

/** What somebody answered: their words, or the name of what they picked. */
function answer(events: RunEvent[], event: Of<'answered'>): string {
  if (event.text) return event.text
  const asked = events.slice(0, events.indexOf(event)).reverse().find((e) => e.type === 'question')
  return (asked?.type === 'question' && event.choice !== null && asked.options[event.choice]?.name) || 'You choose'
}

function NotDrawn({ events, live }: { events: Of<'not_drawn'>[]; live: boolean }): ReactElement {
  const names = events.map((e) => e.screen)
  const listed = names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}` : names[0]
  return (
    <>
      <p className="bad-text">
        {listed} {names.length > 1 ? "weren't" : "wasn't"} drawn. {[...new Set(events.map((e) => e.text))].join(' ')}
      </p>
      <div className="asks">
        <button type="button" className="ask-chip" disabled={live} onClick={() => send(`Draw ${listed}, and stitch ${names.length > 1 ? 'them' : 'it'} to the other screens.`)}>
          Try again
        </button>
      </div>
    </>
  )
}

type Group = Of<'screen'>[] | Of<'not_drawn'>[]

/** Screens that came one after the other are shown side by side, and what went wrong is said once. */
function grouped(events: RunEvent[]): (RunEvent | Group)[] {
  const out: (RunEvent | Group)[] = []
  for (const event of events) {
    if (SILENT.has(event.type)) continue
    const last = out[out.length - 1]
    if (event.type !== 'screen' && event.type !== 'not_drawn') out.push(event)
    else if (Array.isArray(last) && last[0].type === event.type) (last as RunEvent[]).push(event)
    else out.push([event] as Group)
  }
  return out
}

function RunView({ run, latest }: { run: Run; latest: boolean }): ReactElement {
  const live = useRuns((s) => s.live)
  const bits = grouped(run.events)
  const asking = run.state === 'asking'
  const over = [...run.events].reverse().find((e) => e.type === 'finished' || e.type === 'stopped' || e.type === 'failed')
  return (
    <>
      <div className="bit you">
        <p className="words">{run.prompt}</p>
        {run.asked.pointed && <p className="small">About “{run.asked.pointed.text.slice(0, 80) || 'the part you pointed at'}”</p>}
        {run.asked.pictures && run.asked.pictures.length > 0 && (
          <div className="pics">
            {run.asked.pictures.map((p) => (
              <span className="pic" key={p}>
                <img src={fileUrl(p)} alt="Your picture" />
              </span>
            ))}
          </div>
        )}
      </div>
      {bits.map((bit, i) => {
        const last = i === bits.length - 1 && latest && run.id !== live
        if (Array.isArray(bit) && bit[0].type === 'not_drawn') {
          return (
            <div className={`bit ${last ? 'last' : ''}`} key={i}>
              <NotDrawn events={bit as Of<'not_drawn'>[]} live={Boolean(live)} />
            </div>
          )
        }
        if (Array.isArray(bit)) {
          return (
            <div className={`bit ${last ? 'last' : ''}`} key={i}>
              <div className="screens">
                {(bit as Of<'screen'>[]).map((s, k) => (
                  <div key={`${s.id}-${k}`}>
                    <Shot id={s.id} name={s.screen} shot={s.shot} device={s.device} />
                    <small>{s.screen}</small>
                  </div>
                ))}
              </div>
            </div>
          )
        }
        const yours = bit.type === 'steer' || bit.type === 'answered'
        const words = bit.type === 'steer' ? bit.text : bit.type === 'answered' ? answer(run.events, bit) : ''
        return (
          <div className={`bit ${yours ? 'you' : ''} ${last ? 'last' : ''}`} key={i}>
            {yours ? <p className="words">{words}</p> : <Bit event={bit} live={Boolean(live)} open={asking && i === bits.length - 1} />}
            {last && over && 'spent' in over && (
              <p className="spent-line">
                {[money(over.spent), run.started_at && ago(run.started_at)].filter(Boolean).join(' · ')}
              </p>
            )}
          </div>
        )
      })}
    </>
  )
}

export function Thread(): ReactElement {
  const runs = useRuns((s) => s.runs)
  const box = useRef<HTMLDivElement>(null)
  const stuck = useRef(true)
  const size = runs.reduce((n, r) => n + r.events.length + 1, 0)

  // Follows along, unless somebody scrolled up to read.
  useLayoutEffect(() => {
    if (stuck.current && box.current) box.current.scrollTop = box.current.scrollHeight
  }, [size])
  useEffect(() => {
    stuck.current = true
  }, [runs.length])
  // Pictures arrive later, and push the end down.
  const inside = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!inside.current) return
    const watch = new ResizeObserver(() => {
      if (stuck.current && box.current) box.current.scrollTop = box.current.scrollHeight
    })
    watch.observe(inside.current)
    if (box.current) watch.observe(box.current)
    return () => watch.disconnect()
  }, [])

  return (
    <div
      className="thread-list"
      ref={box}
      onScroll={(e) => {
        const b = e.currentTarget
        stuck.current = b.scrollHeight - b.scrollTop - b.clientHeight < 60
      }}
    >
      <div ref={inside}>
        {runs.length === 0 && <p className="hint">Say what you'd like, and the agent starts.</p>}
        {runs.map((r, i) => (
          <RunView key={r.id} run={r} latest={i === runs.length - 1} />
        ))}
      </div>
    </div>
  )
}
