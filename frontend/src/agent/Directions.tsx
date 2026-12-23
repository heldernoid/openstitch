import type { ReactElement } from 'react'
import { useState } from 'react'
import { shotUrl } from '../lib/api'
import type { Option } from '../lib/api'
import { useRuns } from '../store/run'

/** Three ways to go, large enough to feel the difference. */
export function Directions({ text, options }: { text: string; options: Option[] }): ReactElement {
  const say = useRuns((s) => s.say)
  const [other, setOther] = useState('')
  return (
    <div className="choose">
      <h2>{text}</h2>
      <p>You can change everything about it later.</p>
      <div className="choose-grid">
        {options.map((o, i) => (
          <button type="button" className="choice" key={o.name} onClick={() => void say('', i)}>
            <div className="face" style={{ background: o.colors?.background }}>
              {o.shot && <img src={shotUrl(o.shot)} alt={`The opening in ${o.name}`} />}
            </div>
            <div className="about">
              <b>{o.name}</b>
              <p>{o.text}</p>
              <span className="swatches">
                {['background', 'surface-alt', 'primary', 'accent', 'on-background'].map((k) => (
                  <i key={k} style={{ background: o.colors?.[k] }} />
                ))}
              </span>
            </div>
          </button>
        ))}
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (other.trim()) void say(other.trim())
        }}
      >
        <input className="field" aria-label="Something else" placeholder="None of these? Say what you'd rather have, or mix them" value={other} onChange={(e) => setOther(e.target.value)} />
        <button className="btn" disabled={!other.trim()}>
          Go with that
        </button>
      </form>
    </div>
  )
}
