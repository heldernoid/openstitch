import type { ReactElement } from 'react'
import { useUi } from '../store/ui'
import { IconButton } from '../ui/Icon'
import { Pop } from '../ui/Pop'
import { drape } from './cloth'
import type { Theme } from './themes'
import { THEMES, tokensOf } from './themes'

function Swatch({ theme }: { theme: Theme }): ReactElement {
  const t = tokensOf(theme)
  return (
    <span className="theme-face" style={{ background: `linear-gradient(120deg, ${theme.silk.join(', ')})` }}>
      <canvas width={264} height={150} ref={(c) => void (c && drape(c, theme))} />
      <span style={{ background: t['--bg-surface'] }}>
        <i style={{ background: t['--text'] }} />
        <i style={{ background: t['--primary'] }} />
      </span>
    </span>
  )
}

export function ThemePicker(): ReactElement {
  const now = useUi((s) => s.theme)
  const setTheme = useUi((s) => s.setTheme)
  return (
    <Pop className="down end themes" button={(props) => <IconButton icon="theme" label="Theme" {...props} />}>
      {() =>
        [false, true].map((dark) => (
          <div key={String(dark)}>
            <p className="pop-title">{dark ? 'Dark' : 'Light'}</p>
            <div className="theme-grid">
              {THEMES.filter((t) => t.dark === dark).map((t) => (
                <button type="button" key={t.id} aria-pressed={t.id === now} onClick={() => setTheme(t.id)}>
                  <Swatch theme={t} />
                  {t.name}
                </button>
              ))}
            </div>
          </div>
        ))
      }
    </Pop>
  )
}
