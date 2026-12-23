import type { ReactElement } from 'react'
import { useEffect } from 'react'
import { useLibrary } from '../store/library'
import { Icon } from '../ui/Icon'
import { LookCard } from '../ui/LookCard'
import { Pop } from '../ui/Pop'

export function LookPicker({ value, onChange }: { value: string; onChange: (look: string) => void }): ReactElement {
  const looks = useLibrary((s) => s.looks)
  const brands = useLibrary((s) => s.brands)
  const load = useLibrary((s) => s.loadLooks)
  useEffect(() => void load(), [load])

  const name =
    looks.find((l) => l.id === value)?.name ?? brands.find((b) => `brand:${b.name}` === value)?.label ?? 'The agent chooses the look'
  return (
    <Pop
      className="down start looks"
      button={(props) => (
        <button type="button" className="btn small" {...props}>
          <Icon name="brush" size={16} />
          {name}
          <Icon name="down" size={14} />
        </button>
      )}
    >
      {(close) => {
        const choose = (look: string) => {
          onChange(look)
          close()
        }
        return (
          <>
            <button type="button" className="menu-item" onClick={() => choose('')}>
              <Icon name={value ? 'brush' : 'check'} />
              <span>
                <b>The agent chooses</b>
                <small>From what the product is. Usually the best idea.</small>
              </span>
            </button>
            <p className="pop-title">Looks</p>
            <div className="look-grid">
              {looks.map((l) => (
                <LookCard key={l.id} name={l.name} design={l.design} chosen={l.id === value} onClick={() => choose(l.id)} />
              ))}
            </div>
            {brands.length > 0 && <p className="pop-title">In the style of</p>}
            <div className="look-grid">
              {brands.map((b) => (
                <button type="button" key={b.name} className="menu-item" aria-pressed={value === `brand:${b.name}`} onClick={() => choose(`brand:${b.name}`)}>
                  <span className="swatches">
                    {(b.colors.length ? b.colors : [b.accent]).slice(0, 4).map((c, i) => (
                      <i key={i} style={{ background: c }} />
                    ))}
                  </span>
                  {b.label}
                </button>
              ))}
            </div>
          </>
        )
      }}
    </Pop>
  )
}
