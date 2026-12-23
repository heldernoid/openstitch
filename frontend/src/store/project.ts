import { create } from 'zustand'
import * as api from '../lib/api'
import type { DesignChange, History, Project, Screen } from '../lib/api'
import { change } from '../lib/edit'
import { attempt, useUi } from './ui'

interface ProjectState {
  project: Project | null
  history: History
  /** Screens whose picture is older than they are. They're shown live until there's a new one. */
  stale: Set<string>
  /** A design being tried out, before it's kept. */
  trying: Record<string, string> | null
  tryOut: (vars: Record<string, string> | null) => void
  load: (id: string) => Promise<boolean>
  refresh: () => Promise<void>
  close: () => void
  rename: (name: string) => Promise<void>
  restyle: (change: DesignChange, what: string) => Promise<void>
  editElement: (screen: Screen, path: number[], what: string, how: (e: Element, doc: Document) => void) => Promise<void>
  editCode: (screen: Screen, code: string) => Promise<string[] | undefined>
  renameScreen: (id: string, name: string) => Promise<void>
  removeScreen: (id: string) => Promise<void>
  keepTake: (id: string) => Promise<void>
  bringBack: (id: string, version: string) => Promise<void>
  place: (spots: Record<string, [number, number]>) => void
  undo: (redo?: boolean) => Promise<void>
}

const EMPTY: History = { changes: [], undo: null, redo: null }
let looking = 0

export const useProject = create<ProjectState>((set, get) => {
  const id = () => get().project?.id ?? ''

  /** Takes in a newer version of the project, and finds out whose picture is out of date. */
  function take(next: Project) {
    set((s) => {
      const stale = new Set(s.stale)
      const before = new Map(s.project?.screens.map((x) => [x.id, x]))
      for (const x of next.screens) {
        const was = before.get(x.id)
        if (was && was.code !== x.code && was.shot === x.shot) stale.add(x.id)
      }
      return { project: next, stale }
    })
    const { selected, select } = useUi.getState()
    if (selected && !next.screens.some((x) => x.id === selected)) select(null)
    void lookAgain()
    void readHistory()
  }

  function swap(screen: Screen) {
    set((s) => {
      if (!s.project) return s
      const stale = new Set(s.stale)
      stale.delete(screen.id)
      return {
        stale,
        project: { ...s.project, screens: s.project.screens.map((x) => (x.id === screen.id ? { ...x, ...screen } : x)) },
      }
    })
  }

  async function readHistory() {
    const project = id()
    if (!project) return
    const history = await api.projects.history(project).catch(() => null)
    if (history && id() === project) set({ history })
  }

  /** New pictures, a little after the last change, so dragging a slider doesn't ask for a hundred. */
  async function lookAgain() {
    const turn = ++looking
    await new Promise((done) => setTimeout(done, 1200))
    const project = id()
    for (const screen of [...get().stale]) {
      if (turn !== looking || id() !== project) return
      const seen = await api.screens.look(project, screen).catch(() => null)
      if (turn !== looking || id() !== project) return
      if (seen) swap(seen)
    }
  }

  return {
    project: null,
    history: EMPTY,
    stale: new Set(),
    trying: null,
    tryOut: (trying) => set({ trying }),

    load: async (wanted) => {
      const project = await attempt(api.projects.get(wanted))
      if (!project) return false
      set({ project, history: EMPTY, stale: new Set(), trying: null })
      void readHistory()
      return true
    },
    refresh: async () => {
      const project = await api.projects.get(id()).catch(() => null)
      if (project && project.id === id()) take(project)
    },
    close: () => {
      looking++
      set({ project: null, history: EMPTY, stale: new Set(), trying: null })
    },
    rename: async (name) => {
      const next = await attempt(api.projects.rename(id(), name))
      if (next) take(next)
    },
    restyle: async (wanted, what) => {
      const next = await attempt(api.projects.design(id(), wanted, what))
      set({ trying: null })
      if (!next) return
      take(next)
      if (next.moved.length) useUi.getState().toast(`So it can be read: ${next.moved.join('; ')}.`)
    },
    editElement: async (screen, path, what, how) => {
      const made = change(screen.code, path, how)
      if (!made) return
      if (made.part) {
        const next = await attempt(api.projects.part(id(), made.part, made.code))
        if (next) take(next)
        return
      }
      set((s) => ({ stale: new Set(s.stale).add(screen.id) }))
      const next = await attempt(api.screens.change(id(), screen.id, { code: made.code, note: what }))
      if (next) swap(next)
      void readHistory()
    },
    editCode: async (screen, code) => {
      const next = await attempt(api.screens.change(id(), screen.id, { code }))
      if (next) swap(next)
      void readHistory()
      return next?.trouble
    },
    renameScreen: async (screen, name) => {
      if (await attempt(api.screens.change(id(), screen, { name }))) await get().refresh()
    },
    removeScreen: async (screen) => {
      const next = await attempt(api.screens.remove(id(), screen))
      if (next) take(next)
    },
    keepTake: async (screen) => {
      const next = await attempt(api.screens.keep(id(), screen))
      if (next) take(next)
    },
    bringBack: async (screen, version) => {
      const next = await attempt(api.screens.bringBack(id(), screen, version))
      if (next) swap(next)
      void readHistory()
    },
    place: (spots) => {
      set((s) =>
        s.project
          ? {
              project: {
                ...s.project,
                screens: s.project.screens.map((x) => (spots[x.id] ? { ...x, x: spots[x.id][0], y: spots[x.id][1] } : x)),
              },
            }
          : s,
      )
      void attempt(api.projects.spots(id(), spots))
    },
    undo: async (redo = false) => {
      const { undo: back, redo: again } = get().history
      const what = redo ? again : back
      if (!what) return
      const told = await attempt(api.projects.undo(id(), redo))
      if (!told) return
      take(told.project)
      set({ history: told.history })
      useUi.getState().toast(`${redo ? 'Did again' : 'Undid'}: ${what}`)
    },
  }
})
