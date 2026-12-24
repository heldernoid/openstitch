import type { ReactElement } from 'react'
import { useEffect, useState } from 'react'
import type { Screen } from '../lib/api'
import type { PointedElement } from '../lib/bridge'
import { classOf, nextSize, setClass, type Kind } from '../lib/edit'
import { DEVICES, plainProblem } from '../lib/words'
import { useProject } from '../store/project'
import { useRuns } from '../store/run'
import { useUi } from '../store/ui'
import { Icon } from '../ui/Icon'

const INKS = ['on-background', 'muted', 'primary', 'accent', 'on-primary', 'success', 'warning', 'error']
const FILLS = ['transparent', 'background', 'surface', 'surface-alt', 'primary', 'accent']

function ask(text: string) {
  useUi.getState().setDraft(text)
  document.querySelector<HTMLTextAreaElement>('.panel textarea')?.focus()
}

function Inks({ label, names, prefix, now, onPick }: { label: string; names: string[]; prefix: string; now: string; onPick: (value: string) => void }): ReactElement {
  const colors = useProject((s) => s.project?.design?.colors)
  return (
    <div>
      <span className="label">{label}</span>
      <div className="inks">
        {names.map((n) => (
          <button
            type="button"
            key={n}
            title={n}
            aria-label={n}
            aria-pressed={now === `${prefix}-${n}`}
            style={{ background: colors?.[n] ?? 'transparent' }}
            onClick={() => onPick(now === `${prefix}-${n}` ? '' : `${prefix}-${n}`)}
          />
        ))}
      </div>
    </div>
  )
}

// One list, not a new one each time, or the store thinks something changed and never rests.
const NONE: Screen[] = []

/** What pressing it does. Reads and writes the same data-… the agent uses. */
function Does({ screen, element }: { screen: Screen; element: PointedElement }): ReactElement {
  const screens = useProject((s) => s.project?.screens ?? NONE)
  const edit = useProject((s) => s.editElement)
  const told = new DOMParser().parseFromString(element.html, 'text/html').body.firstElementChild
  const now = element.goto !== null ? `goto:${element.goto}` : told?.hasAttribute('data-say') ? 'say' : told?.hasAttribute('data-press') ? 'press' : told?.hasAttribute('data-add') ? 'add' : told?.hasAttribute('data-open') ? 'open' : ''
  const [words, setWords] = useState(told?.getAttribute('data-say') ?? '')

  function stitch(value: string) {
    const [kind, to] = value.split(/:(.*)/s)
    void edit(screen, element.path, kind === 'goto' ? `Leads to ${to}` : 'Changed what it does', (e) => {
      const link = e.closest('[data-goto], a, button') ?? e
      for (const name of ['goto', 'say', 'press']) link.removeAttribute(`data-${name}`)
      if (kind === 'goto') link.setAttribute('data-goto', to)
      if (kind === 'press') link.setAttribute('data-press', '')
      if (kind === 'say') link.setAttribute('data-say', words || 'Done')
    })
  }

  return (
    <div>
      <label className="label">
        When it's pressed
        <select className="select" value={now} onChange={(e) => stitch(e.target.value)}>
          <option value="">Nothing happens</option>
          {(now === 'add' || now === 'open') && <option value={now}>{now === 'add' ? 'Adds to a list' : 'Opens something here'}</option>}
          <optgroup label="Go to">
            {screens.filter((s) => !s.take_of).map((s) => (
              <option key={s.id} value={`goto:${s.name}`}>
                {s.name}
              </option>
            ))}
            <option value="goto:back">Back to where they were</option>
            <option value="goto:start">The start</option>
          </optgroup>
          <optgroup label="Stay here">
            <option value="press">Turn on or off, like a heart</option>
            <option value="say">Show a short message</option>
          </optgroup>
        </select>
      </label>
      {now === 'say' && (
        <input
          className="field"
          style={{ marginTop: 8 }}
          aria-label="The message"
          value={words}
          onChange={(e) => setWords(e.target.value)}
          onBlur={() => words !== told?.getAttribute('data-say') && stitch('say')}
        />
      )}
      <p className="hint" style={{ marginTop: 6 }}>
        For anything more, like opening a form or adding to a list,{' '}
        <button type="button" className="hint" style={{ textDecoration: 'underline' }} onClick={() => ask('When this is pressed, ')}>
          tell the agent
        </button>
        .
      </p>
    </div>
  )
}

function Part({ screen, element }: { screen: Screen; element: PointedElement }): ReactElement {
  const edit = useProject((s) => s.editElement)
  const setPointed = useUi((s) => s.point)
  const [words, setWords] = useState(element.text)
  const [photo, setPhoto] = useState(element.photo ?? '')
  useEffect(() => {
    setWords(element.text)
    setPhoto(element.photo ?? '')
  }, [element])

  const live = screen.framework === 'html_tailwind'
  function style(kind: Kind, value: string, what: string) {
    void edit(screen, element.path, what, (e) => {
      setClass(e, kind, value)
      setPointed(screen.id, { ...element, classes: e.getAttribute('class') ?? '' })
    })
  }
  if (!live) return <p className="hint">This older screen can only be changed by asking the agent.</p>

  return (
    <>
      {element.words && (
        <label className="label">
          Words
          <textarea
            className="field"
            rows={Math.min(6, Math.ceil(words.length / 34) + 1)}
            value={words}
            onChange={(e) => setWords(e.target.value)}
            onBlur={() => {
              if (words === element.text) return
              void edit(screen, element.path, 'Changed the words', (e) => {
                e.textContent = words
                setPointed(screen.id, { ...element, text: words })
              })
            }}
          />
        </label>
      )}
      {element.photo !== null && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void edit(screen, element.path, `Another photo: ${photo}`, (el) => {
              el.setAttribute('data-photo', photo)
              el.removeAttribute('src')
            })
          }}
        >
          <label className="label">
            What's in the photo
            <input className="field" value={photo} onChange={(e) => setPhoto(e.target.value)} />
          </label>
          <button className="btn small" style={{ marginTop: 8 }} disabled={!photo.trim()}>
            Find one
          </button>
        </form>
      )}
      <Does screen={screen} element={element} key={element.path.join()} />
      {element.tag !== 'img' && (
        <>
          <div className="row">
            <div className="seg" role="group" aria-label="Size of the words" style={{ flex: 1 }}>
              <button type="button" onClick={() => style('size', nextSize(element.classes, -1), 'Smaller')}>
                Smaller
              </button>
              <button type="button" onClick={() => style('size', nextSize(element.classes, 1), 'Larger')}>
                Larger
              </button>
            </div>
            <div className="seg" role="group" aria-label="Weight">
              {[
                ['font-normal', 'Thin'],
                ['font-bold', 'Bold'],
              ].map(([value, label]) => (
                <button type="button" key={value} aria-pressed={classOf(element.classes, 'weight') === value} onClick={() => style('weight', value, label)}>
                  {label}
                </button>
              ))}
            </div>
          </div>
          <div className="seg" role="group" aria-label="Where the words sit">
            {[
              ['text-start', 'Start'],
              ['text-center', 'Middle'],
              ['text-end', 'End'],
            ].map(([value, label]) => (
              <button type="button" key={value} aria-pressed={classOf(element.classes, 'align') === value} onClick={() => style('align', value, label)}>
                {label}
              </button>
            ))}
          </div>
          <Inks label="Colour" names={INKS} prefix="text" now={classOf(element.classes, 'ink')} onPick={(v) => style('ink', v, 'Changed a colour')} />
          <Inks label="Behind it" names={FILLS} prefix="bg" now={classOf(element.classes, 'fill')} onPick={(v) => style('fill', v, 'Changed a colour')} />
        </>
      )}
      <div className="row">
        <button type="button" className="btn small" onClick={() => ask('')}>
          Ask the agent about this
        </button>
        <button
          type="button"
          className="btn small bare danger"
          onClick={() => {
            void edit(screen, element.path, 'Took a part away', (e) => e.remove())
            useUi.getState().unpoint()
          }}
        >
          <Icon name="trash" size={16} />
          Remove
        </button>
      </div>
    </>
  )
}

function Whole({ screen }: { screen: Screen }): ReactElement {
  const [name, setName] = useState(screen.name)
  const rename = useProject((s) => s.renameScreen)
  const remove = useProject((s) => s.removeScreen)
  const start = useRuns((s) => s.start)
  const live = useRuns((s) => s.live !== null)
  const { play, setPointing, select } = useUi()
  useEffect(() => setName(screen.name), [screen.name])
  const send = (prompt: string) => void start({ prompt, screen: screen.name })
  return (
    <>
      <label className="label">
        Name
        <input
          className="field"
          value={name}
          onChange={(e) => setName(e.target.value)}
          onBlur={() => (name.trim() && name !== screen.name ? void rename(screen.id, name.trim()) : setName(screen.name))}
          onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
        />
      </label>
      <p className="hint">
        For {DEVICES[screen.device].label.toLowerCase()}, {DEVICES[screen.device].width} wide
      </p>
      <div className="row">
        <button type="button" className="btn small" onClick={() => play(screen.name)}>
          <Icon name="play" size={14} />
          Use it from here
        </button>
        <button type="button" className="btn small" onClick={() => setPointing(true)}>
          <Icon name="point" size={14} />
          Change a part
        </button>
      </div>
      {screen.problems.length > 0 && (
        <div>
          <h3>Measured on this screen</h3>
          <ul style={{ display: 'grid', gap: 8, margin: '8px 0 12px' }}>
            {screen.problems.map((p) => (
              <li className="problem" key={p}>
                <i />
                <span>{plainProblem(p)}</span>
              </li>
            ))}
          </ul>
          <button type="button" className="btn small" disabled={live} onClick={() => send(`Fix what was measured on ${screen.name}: ${screen.problems.map(plainProblem).join('; ')}`)}>
            Fix these
          </button>
        </div>
      )}
      <div>
        <h3>Ask the agent for</h3>
        <div className="asks">
          {[
            ['Two other versions, side by side', `Make two other takes of ${screen.name}, truly different in layout.`],
            ['More real content', `Make ${screen.name} richer: more real content, and what people would need next.`],
            ['A simpler one', `Make ${screen.name} simpler. Keep only what matters.`],
          ].map(([label, prompt]) => (
            <button type="button" className="ask-chip" key={label} disabled={live} onClick={() => send(prompt)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      <button
        type="button"
        className="btn small bare danger"
        style={{ justifySelf: 'start' }}
        disabled={live}
        onClick={() => {
          select(null)
          void remove(screen.id)
        }}
      >
        <Icon name="trash" size={16} />
        Remove this screen
      </button>
    </>
  )
}

export function ElementTab(): ReactElement {
  const selected = useUi((s) => s.selected)
  const pointed = useUi((s) => s.pointed)
  const screen = useProject((s) => s.project?.screens.find((x) => x.id === (pointed?.screen ?? selected)))
  if (!screen) return <p className="hint">Choose a screen, or point at something on it, to change it by hand.</p>
  return pointed ? <Part screen={screen} element={pointed.element} /> : <Whole screen={screen} key={screen.id} />
}
