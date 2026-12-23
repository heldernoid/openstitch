import type { ReactElement } from 'react'
import { useUi } from '../store/ui'
import { IconButton } from './Icon'

export function ThemeButton(): ReactElement {
  const theme = useUi((s) => s.theme)
  const setTheme = useUi((s) => s.setTheme)
  return (
    <IconButton
      icon={theme === 'dark' ? 'sun' : 'moon'}
      label={theme === 'dark' ? 'Light' : 'Dark'}
      onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
    />
  )
}
