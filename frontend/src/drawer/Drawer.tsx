import type { ReactElement } from 'react'
import { lazy, Suspense } from 'react'
import { useUi, type Tab } from '../store/ui'
import { IconButton } from '../ui/Icon'
import { DesignTab } from './DesignTab'
import { ElementTab } from './ElementTab'
import { HistoryTab } from './HistoryTab'

const CodeTab = lazy(() => import('./CodeTab').then((m) => ({ default: m.CodeTab })))
const TABS: [Tab, string][] = [
  ['element', 'Screen'],
  ['design', 'Design'],
  ['code', 'Code'],
  ['history', 'History'],
]

export function Drawer(): ReactElement | null {
  const tab = useUi((s) => s.tab)
  const open = useUi((s) => s.open)
  if (!tab) return null
  return (
    <aside className={`drawer ${tab === 'code' ? 'wide' : ''}`} aria-label="Change it by hand">
      <div className="tabs" role="tablist">
        {TABS.map(([id, name]) => (
          <button type="button" role="tab" key={id} aria-selected={tab === id} onClick={() => open(id)}>
            {name}
          </button>
        ))}
        <IconButton icon="close" label="Close" onClick={() => open(null)} />
      </div>
      {tab === 'code' ? (
        <Suspense fallback={null}>
          <CodeTab />
        </Suspense>
      ) : (
        <div className="drawer-body">{tab === 'element' ? <ElementTab /> : tab === 'design' ? <DesignTab /> : <HistoryTab />}</div>
      )}
    </aside>
  )
}
