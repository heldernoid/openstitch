import type { ReactElement } from 'react'
import { useEffect, useSyncExternalStore } from 'react'
import { Home } from './home/Home'
import { Library } from './library/Library'
import { Settings } from './settings/Settings'
import { useLibrary } from './store/library'
import { useUi } from './store/ui'
import { Toasts } from './ui/Toasts'
import { Workspace } from './Workspace'

function onHash(then: () => void) {
  window.addEventListener('hashchange', then)
  return () => window.removeEventListener('hashchange', then)
}

export default function App(): ReactElement {
  const hash = useSyncExternalStore(onHash, () => window.location.hash)
  const theme = useUi((s) => s.theme)
  const settings = useUi((s) => s.settings)
  const library = useUi((s) => s.library)
  const loadModels = useLibrary((s) => s.loadModels)
  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])
  useEffect(() => void loadModels(), [loadModels])

  const project = /^#\/p\/([\w-]+)/.exec(hash)?.[1]
  return (
    <>
      {project ? <Workspace id={project} key={project} /> : <Home />}
      {settings && <Settings />}
      {library && <Library />}
      <Toasts />
    </>
  )
}
