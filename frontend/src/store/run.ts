import { create } from 'zustand'
import * as api from '../lib/api'
import type { Ask, Run, RunEvent } from '../lib/api'
import { useProject } from './project'
import { attempt } from './ui'

export interface Drawing {
  screen: string
  id: string | null
  device: api.Device
  takeOf: string | null
  code: string
}

interface RunStore {
  runs: Run[]
  /** The run that's going on now, if there is one. */
  live: string | null
  doing: string
  /** Screens being drawn right now, by name. */
  drawing: Record<string, Drawing>
  load: (project: string) => Promise<void>
  start: (ask: Ask) => Promise<boolean>
  say: (text: string, choice?: number | null) => Promise<void>
  stop: () => Promise<void>
  close: () => void
}

const OVER = new Set(['finished', 'stopped', 'failed'])
/** After these, the project isn't what it was. */
const CHANGES = new Set(['design', 'part', 'screen', 'fixed', 'edited', 'stitched', 'renamed', 'removed', 'done', ...OVER])

let socket: WebSocket | null = null
let refreshing: ReturnType<typeof setTimeout> | null = null

function refreshSoon() {
  refreshing ??= setTimeout(() => {
    refreshing = null
    void useProject.getState().refresh()
  }, 150)
}

export const useRuns = create<RunStore>((set, get) => {
  function hear(run: string, event: RunEvent) {
    if (event.type === 'doing') return set({ doing: event.text })
    if (event.type === 'ink') {
      return set((s) => {
        const was = s.drawing[event.screen]
        if (!was) return s
        const code = event.from ? was.code.slice(0, event.from) + event.code : event.code
        return { drawing: { ...s.drawing, [event.screen]: { ...was, code } } }
      })
    }
    set((s) => {
      const drawing = { ...s.drawing }
      if (event.type === 'drawing') {
        const { screen, id, device, take_of: takeOf } = event
        drawing[screen] = { screen, id, device, takeOf, code: '' }
      }
      if (event.type === 'not_drawn') delete drawing[event.screen]
      if (event.type === 'screen') delete drawing[event.screen]
      const over = OVER.has(event.type)
      return {
        drawing: over ? {} : drawing,
        doing: over ? '' : s.doing,
        live: over ? null : s.live,
        runs: s.runs.map((r) => {
          if (r.id !== run || (event.seq && r.events.some((e) => e.seq === event.seq))) return r
          const state = over ? (event.type as Run['state']) : event.type === 'question' ? 'asking' : 'running'
          return { ...r, state, spent: 'spent' in event ? event.spent : r.spent, events: [...r.events, event] }
        }),
      }
    })
    if (CHANGES.has(event.type)) refreshSoon()
  }

  function follow(run: string, after = 0, tries = 0) {
    socket?.close()
    const mine = new WebSocket(api.socketUrl(`/ws/runs/${run}?after=${after}`))
    socket = mine
    mine.onmessage = (message: MessageEvent<string>) => {
      tries = 0
      hear(run, JSON.parse(message.data) as RunEvent)
    }
    mine.onclose = () => {
      if (socket !== mine) return
      socket = null
      if (get().live !== run) return
      const seen = Math.max(0, ...(get().runs.find((r) => r.id === run)?.events.map((e) => e.seq ?? 0) ?? []))
      if (tries < 8) setTimeout(() => get().live === run && follow(run, seen, tries + 1), 500 * 2 ** Math.min(tries, 4))
      else set({ live: null, doing: '', drawing: {} })
    }
  }

  return {
    runs: [],
    live: null,
    doing: '',
    drawing: {},
    load: async (project) => {
      const runs = (await attempt(api.runs.list(project))) ?? []
      const going = runs.find((r) => r.state === 'running' || r.state === 'asking')
      set({ runs, live: going?.id ?? null, doing: '', drawing: {} })
      if (going) {
        // From the start, so screens that are half drawn are there too.
        set({ runs: runs.map((r) => (r === going ? { ...r, events: [] } : r)) })
        follow(going.id)
      }
    },
    start: async (ask) => {
      const project = useProject.getState().project
      if (!project) return false
      const made = await attempt(api.runs.start(project.id, ask))
      if (!made) return false
      const run: Run = {
        id: made.id,
        prompt: ask.prompt,
        asked: ask,
        state: 'running',
        model: ask.model ?? '',
        spent: 0,
        started_at: new Date().toISOString(),
        events: [],
      }
      set((s) => ({ runs: [...s.runs, run], live: made.id, doing: 'Starting', drawing: {} }))
      follow(made.id)
      return true
    },
    say: async (text, choice = null) => {
      const { live } = get()
      if (live) await attempt(api.runs.say(live, text, choice))
    },
    stop: async () => {
      const { live } = get()
      if (live) await attempt(api.runs.stop(live))
    },
    close: () => {
      const was = socket
      socket = null
      was?.close()
      set({ runs: [], live: null, doing: '', drawing: {} })
    },
  }
})

/** The question that's waiting for an answer. */
export function waiting(run: Run | undefined): Extract<RunEvent, { type: 'question' }> | null {
  if (run?.state !== 'asking') return null
  const last = [...run.events].reverse().find((e) => e.type === 'question' || e.type === 'answered')
  return last?.type === 'question' ? last : null
}
