import type { ReactElement } from 'react'
import { useState } from 'react'
import type { ModelEntry } from '../lib/api'
import { useLibrary } from '../store/library'
import { useUi } from '../store/ui'
import { Icon } from '../ui/Icon'
import { Pop } from '../ui/Pop'

const PROVIDERS: Record<string, string> = {
  ollama: 'On this computer',
  openrouter: 'OpenRouter',
  anthropic: 'Anthropic',
  openai: 'OpenAI',
  gemini: 'Google',
}

function about(m: ModelEntry): string {
  const cost = m.place ? `Runs on ${m.place}` : m.local ? 'Free, runs here' : m.price_out ? `$${m.price_in.toFixed(2)} in, $${m.price_out.toFixed(2)} out per million` : ''
  return [cost, m.sees ? '' : "can't see pictures", m.small ? 'gets more help' : ''].filter(Boolean).join(' · ')
}

export function ModelPicker(): ReactElement {
  const models = useLibrary((s) => s.models)
  const choose = useLibrary((s) => s.choose)
  const show = useUi((s) => s.show)
  const [query, setQuery] = useState('')
  const chosen = models?.models.find((m) => m.id === models.chosen)

  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  const found = (models?.models ?? []).filter((m) => words.every((w) => `${m.id} ${m.name} ${m.place}`.toLowerCase().includes(w)))
  const good = found.filter((m) => m.good)
  const places = [...new Set(found.filter((m) => m.place).map((m) => m.place))]
  const groups: [string, ModelEntry[]][] = [
    ['Good at this', good],
    ...Object.entries(PROVIDERS).map(([id, name]): [string, ModelEntry[]] => [name, found.filter((m) => m.provider === id && !m.good && !m.place).slice(0, 60)]),
    ...places.map((place): [string, ModelEntry[]] => [place, found.filter((m) => m.place === place && !m.good).slice(0, 60)]),
  ]

  return (
    <Pop
      className="up end models"
      button={(props) => (
        <button type="button" className="picker-btn" title="Choose the model" {...props}>
          <span>{chosen?.name.replace(/^[^:]+: /, '') ?? (models ? 'Choose a model' : 'Loading models')}</span>
          <Icon name="down" size={14} />
        </button>
      )}
    >
      {(close) => (
        <>
          <input className="field" autoFocus placeholder="Find a model" aria-label="Find a model" value={query} onChange={(e) => setQuery(e.target.value)} />
          <ul role="listbox" aria-label="Models">
            {groups.map(
              ([name, list]) =>
                list.length > 0 && (
                  <li key={name}>
                    <h3>{name}</h3>
                    {list.map((m) => (
                      <button
                        type="button"
                        role="option"
                        aria-selected={m.id === models?.chosen}
                        className="model"
                        key={m.id}
                        onClick={() => {
                          void choose(m.id)
                          close()
                        }}
                      >
                        <b>{m.name}</b>
                        {m.id === models?.chosen && <Icon name="check" size={16} />}
                        <small>{about(m)}</small>
                      </button>
                    ))}
                  </li>
                ),
            )}
            {!found.length && <li className="model hint">{models?.models.length ? 'No model has that name.' : 'No models yet.'}</li>}
            <li>
              <button
                type="button"
                className="menu-item"
                onClick={() => {
                  close()
                  show('settings', true)
                }}
              >
                <Icon name="plus" />
                Add models, a server or a key
              </button>
            </li>
          </ul>
        </>
      )}
    </Pop>
  )
}
