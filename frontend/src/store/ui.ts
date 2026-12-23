import { create } from 'zustand'
import type { PointedElement } from '../lib/bridge'

export type Tab = 'element' | 'design' | 'code' | 'history'
export type Theme = 'light' | 'dark'

interface Toast {
  id: number
  text: string
  bad: boolean
}

interface UiState {
  theme: Theme
  selected: string | null
  pointing: boolean
  pointed: { screen: string; element: PointedElement } | null
  tab: Tab | null
  playing: string | null
  /** Every link between screens, not only those of the chosen one. */
  allSeams: boolean
  settings: boolean
  library: boolean
  toasts: Toast[]
  setTheme: (theme: Theme) => void
  select: (screen: string | null) => void
  setPointing: (on: boolean) => void
  point: (screen: string, element: PointedElement) => void
  unpoint: () => void
  open: (tab: Tab | null) => void
  toggleSeams: () => void
  /** Something to put in the box to ask in. */
  draft: string
  setDraft: (draft: string) => void
  play: (screen: string | null) => void
  show: (what: 'settings' | 'library', on: boolean) => void
  toast: (text: string, bad?: boolean) => void
  drop: (id: number) => void
  leave: () => void
}

function firstTheme(): Theme {
  const kept = localStorage.getItem('openstitch-theme')
  if (kept === 'light' || kept === 'dark') return kept
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

let toasts = 0

export const useUi = create<UiState>((set) => ({
  theme: firstTheme(),
  selected: null,
  pointing: false,
  pointed: null,
  tab: null,
  allSeams: true,
  draft: '',
  playing: null,
  settings: false,
  library: false,
  toasts: [],
  setTheme: (theme) => {
    localStorage.setItem('openstitch-theme', theme)
    set({ theme })
  },
  select: (selected) => set((s) => (s.selected === selected ? s : { selected, pointed: null })),
  setPointing: (pointing) => set((s) => ({ pointing, pointed: pointing ? s.pointed : null })),
  point: (screen, element) => set((s) => ({ selected: screen, pointed: { screen, element }, tab: s.tab ?? 'element' })),
  unpoint: () => set({ pointed: null }),
  open: (tab) => set({ tab }),
  toggleSeams: () => set((s) => ({ allSeams: !s.allSeams })),
  setDraft: (draft) => set({ draft }),
  play: (playing) => set({ playing, pointing: false, pointed: null }),
  show: (what, on) => set({ [what]: on }),
  toast: (text, bad = false) => {
    const id = ++toasts
    set((s) => ({ toasts: [...s.toasts.slice(-2), { id, text, bad }] }))
    setTimeout(() => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })), bad ? 9000 : 5000)
  },
  drop: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
  leave: () => set({ selected: null, pointing: false, pointed: null, tab: null, playing: null, draft: '' }),
}))

/** Runs something that may fail, and says so if it does. */
export async function attempt<T>(work: Promise<T>): Promise<T | undefined> {
  try {
    return await work
  } catch (error) {
    useUi.getState().toast(error instanceof Error ? error.message : String(error), true)
    return undefined
  }
}
