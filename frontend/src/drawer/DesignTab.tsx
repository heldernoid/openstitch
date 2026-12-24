import type { ReactElement } from 'react'
import { useEffect, useRef, useState } from 'react'
import type { Design, DesignChange } from '../lib/api'
import { useLibrary } from '../store/library'
import { useProject } from '../store/project'
import { useRuns } from '../store/run'
import { LookCard } from '../ui/LookCard'

const NAMES: Record<string, string> = {
  background: 'Background',
  surface: 'Cards',
  'surface-alt': 'Second background',
  'on-background': 'Text',
  'on-surface': 'Text on cards',
  muted: 'Quiet text',
  border: 'Lines',
  primary: 'Main colour',
  'primary-hover': 'Main, pressed',
  'on-primary': 'Text on main',
  accent: 'Second colour',
  'on-accent': 'Text on second',
  success: 'Good',
  warning: 'Careful',
  error: 'Wrong',
}
const CHOICES: { key: 'buttons' | 'shadow' | 'line' | 'space' | 'tracking' | 'case'; label: string; values: [string, string][] }[] = [
  { key: 'buttons', label: 'Buttons', values: [['square', 'Square'], ['soft', 'Soft'], ['pill', 'Round']] },
  { key: 'space', label: 'Room', values: [['tight', 'Tight'], ['normal', 'Normal'], ['airy', 'Airy']] },
  { key: 'shadow', label: 'Shadows', values: [['none', 'None'], ['soft', 'Soft'], ['lifted', 'Deep'], ['hard', 'Hard']] },
  { key: 'line', label: 'Lines', values: [['none', 'None'], ['thin', 'Thin'], ['thick', 'Thick']] },
  { key: 'tracking', label: 'Headline spacing', values: [['tight', 'Tight'], ['normal', 'Normal'], ['wide', 'Wide']] },
  { key: 'case', label: 'Headline letters', values: [['none', 'As written'], ['uppercase', 'CAPITALS']] },
]
const HEX = /^#[0-9a-f]{6}$/i

function triple(hex: string): string {
  return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(' ')
}

function ColorRow({ name, value, onTry, onKeep }: { name: string; value: string; onTry: (v: string) => void; onKeep: (v: string) => void }): ReactElement {
  const [now, setNow] = useState(value)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  useEffect(() => setNow(value), [value])
  function change(next: string) {
    setNow(next)
    clearTimeout(timer.current)
    if (!HEX.test(next)) return
    onTry(next)
    timer.current = setTimeout(() => onKeep(next), 600)
  }
  const id = `color-${name}`
  return (
    <div className="color-row">
      <input type="color" id={id} value={HEX.test(now) ? now : value} onChange={(e) => change(e.target.value)} />
      <label htmlFor={id}>{NAMES[name] ?? name}</label>
      <input className="field" aria-label={`${NAMES[name] ?? name}, as a code`} value={now} onChange={(e) => change(e.target.value)} onBlur={() => !HEX.test(now) && setNow(value)} />
    </div>
  )
}

function FontField({ label, value, onKeep }: { label: string; value: string; onKeep: (v: string) => void }): ReactElement {
  const [now, setNow] = useState(value)
  useEffect(() => setNow(value), [value])
  const keep = () => (now.trim() && now !== value ? onKeep(now.trim()) : setNow(value))
  return (
    <label className="label">
      {label}
      <input className="field" list="fonts" value={now} onChange={(e) => setNow(e.target.value)} onBlur={keep} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
    </label>
  )
}

export function DesignTab(): ReactElement {
  const design = useProject((s) => s.project?.design)
  const restyle = useProject((s) => s.restyle)
  const tryOut = useProject((s) => s.tryOut)
  const live = useRuns((s) => s.live !== null)
  const looks = useLibrary((s) => s.looks)
  const load = useLibrary((s) => s.loadLooks)
  const [all, setAll] = useState(false)
  useEffect(() => void load(), [load])
  const [radius, setRadius] = useState(0)
  useEffect(() => setRadius(parseInt(design?.radius ?? '0') || 0), [design?.radius])

  if (!design) return <p className="hint">There's no design yet. It comes with the first screens.</p>
  if (live) return <p className="hint">The agent is working on it. You can change the design when it's done.</p>
  const colors = Object.entries(design.colors)
  const main = ['background', 'surface', 'on-background', 'muted', 'primary', 'accent']
  const shown = all ? colors : colors.filter(([k]) => main.includes(k))
  const families = [...new Set(looks.flatMap((l) => [l.design.fonts.headline, l.design.fonts.body]))].sort()

  return (
    <>
      <div>
        <h3>{design.name}</h3>
        <p className="hint">{design.idea}</p>
      </div>
      <div>
        <h3>Colours</h3>
        {shown.map(([name, value]) => (
          <ColorRow
            key={name}
            name={name}
            value={value}
            onTry={(v) => tryOut({ [`--c-${name}`]: triple(v) })}
            onKeep={(v) => void restyle({ colors: { [name]: v } }, `${NAMES[name] ?? name}: ${v}`)}
          />
        ))}
        <button type="button" className="btn small bare" onClick={() => setAll(!all)}>
          {all ? 'Only the main ones' : `All ${colors.length} colours`}
        </button>
      </div>
      <div style={{ display: 'grid', gap: 12 }}>
        <h3>Type</h3>
        <datalist id="fonts">
          {families.map((f) => (
            <option key={f} value={f} />
          ))}
        </datalist>
        <FontField label="Headlines" value={design.fonts.headline} onKeep={(headline) => void restyle({ fonts: { headline } }, `Headlines in ${headline}`)} />
        <FontField label="Text" value={design.fonts.body} onKeep={(body) => void restyle({ fonts: { body } }, `Text in ${body}`)} />
        <label className="label">
          Headline weight
          <select className="select" value={design.weight} onChange={(e) => void restyle({ weight: Number(e.target.value) }, 'Headline weight')}>
            {[300, 400, 500, 600, 700, 800, 900].map((w) => (
              <option key={w}>{w}</option>
            ))}
          </select>
        </label>
        <p className="hint">Any font from Google Fonts.</p>
      </div>
      <div style={{ display: 'grid', gap: 12 }}>
        <h3>Shape</h3>
        <label className="label">
          Corners, {radius}px
          <input
            type="range"
            min={0}
            max={32}
            value={radius}
            style={{ width: '100%', accentColor: 'var(--primary)' }}
            onChange={(e) => {
              setRadius(Number(e.target.value))
              tryOut({ '--r': `${e.target.value}px` })
            }}
            onPointerUp={() => void restyle({ radius: `${radius}px` }, `Corners ${radius}px`)}
            onKeyUp={() => void restyle({ radius: `${radius}px` }, `Corners ${radius}px`)}
          />
        </label>
        {CHOICES.map(({ key, label, values }) => (
          <div className="label" key={key}>
            {label}
            <div className="seg" role="group" aria-label={label}>
              {values.map(([value, name]) => (
                <button type="button" key={value} aria-pressed={design[key] === value} onClick={() => void restyle({ [key]: value } as DesignChange, `${label}: ${name.toLowerCase()}`)}>
                  {name}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
      <div>
        <h3>Another look</h3>
        <p className="hint" style={{ marginBottom: 10 }}>
          Every screen follows at once. Undo brings the old one back.
        </p>
        <div className="look-grid">
          {looks.map((l) => (
            <LookCard key={l.id} name={l.name} design={l.design} chosen={design.name === l.design.name} onClick={() => void restyle(l.design as Design, `The look ${l.name}`)} />
          ))}
        </div>
      </div>
    </>
  )
}
