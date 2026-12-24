// Empty string = same origin (works behind Nginx in Docker)
const BASE = (import.meta.env.VITE_HTTP_BACKEND_URL as string | undefined) ?? 'http://localhost:7001'
const WS = import.meta.env.VITE_WS_BACKEND_URL as string | undefined

export type Device = 'desktop' | 'tablet' | 'phone'
export type Author = 'you' | 'agent'

export interface Design {
  name: string
  idea: string
  colors: Record<string, string>
  fonts: { headline: string; body: string }
  radius: string
  weight: number
  tracking: 'tight' | 'normal' | 'wide'
  case: 'none' | 'uppercase'
  buttons: 'soft' | 'pill' | 'square'
  shadow: 'none' | 'soft' | 'lifted' | 'hard'
  line: 'none' | 'thin' | 'thick'
  space: 'tight' | 'normal' | 'airy'
  notes: string
}

export type DesignChange = Partial<Omit<Design, 'fonts'>> & { fonts?: Partial<Design['fonts']> }

export interface Screen {
  id: string
  name: string
  device: Device
  code: string
  framework: string
  height: number
  shot: string
  problems: string[]
  x: number | null
  y: number | null
  take_of: string | null
  updated_at: string
  links: { name: string; to: string | null }[]
}

export interface Project {
  id: string
  name: string
  device: Device
  design: Design | null
  vars: Record<string, string>
  /** The <head> every screen has, for screens that are still being drawn. */
  head: string
  /** The screen the app starts on. */
  first: string | null
  parts: Record<string, string>
  spent: number
  screens: Screen[]
}

export interface ProjectCard {
  id: string
  name: string
  device: Device
  updated_at: string
  spent: number
  screens: number
  shots: { src: string; device: Device }[]
  colors: Record<string, string> | null
  running: boolean
}

/** A finished project to open as your own. */
export interface Starter {
  id: string
  name: string
  about: string
  device: Device
  colors: Record<string, string>
  screens: number
  shots: string[]
}

export interface Change {
  id: number
  author: Author
  what: string
  undone: number
  run_id: string | null
  created_at: string
}

export interface History {
  changes: Change[]
  undo: string | null
  redo: string | null
}

export interface Version {
  id: string
  note: string
  author: Author
  model: string
  created_at: string
}

export interface Look {
  id: string
  name: string
  for: string[]
  design: Design
}

export interface Brand {
  name: string
  label: string
  accent: string
  colors: string[]
  yours: boolean
}

export interface Block {
  name: string
  group: string
  use: string
  device: string
}

export interface ModelEntry {
  id: string
  name: string
  provider: string
  sees: boolean
  tools: boolean
  price_in: number
  price_out: number
  local: boolean
  small: boolean
  good: boolean
  /** The name of your own server that has it. Empty for Ollama on this computer. */
  place: string
}

export interface Models {
  models: ModelEntry[]
  chosen: string | null
  keys: string[]
  eyes: boolean
}

/** A model server of your own: Ollama, llama.cpp, or anything that speaks like OpenAI. */
export interface Server {
  id: string
  name: string
  url: string
  kind: 'ollama' | 'openai'
  has_key: boolean
  models: number
  /** What to do about it, when something is. */
  note: string
}

type Kept = { ok: true; server: Server } | { ok: false; error: string }

export interface Rule {
  id: string
  text: string
  project_id: string | null
}

export interface Guide {
  id: string
  name: string
  description: string
  instructions: string
  is_active: boolean
}

export interface Pointed {
  screen: string
  html: string
  text: string
}

export interface Ask {
  prompt: string
  model?: string
  device?: Device
  look?: string
  screen?: string
  pointed?: Pointed | null
  pictures?: string[]
  directions?: boolean
}

export interface Option {
  name: string
  text?: string
  shot?: string
  height?: number
  code?: string
  colors?: Record<string, string>
  fonts?: { headline: string; body: string }
}

export interface Guess {
  guess: string
  instead: string[]
}

/** What a run tells while it works. The backend's side of this is agent/runs.py. */
export type RunEvent = { seq?: number; at?: string } & (
  | { type: 'model'; id: string; name: string }
  | { type: 'doing'; text: string }
  | { type: 'ink'; screen: string; from: number; code: string }
  | { type: 'said'; text: string }
  | {
      type: 'design'
      name: string
      idea: string
      colors: Record<string, string>
      fonts: { headline: string; body: string }
      vars: Record<string, string>
      product: string
      device: Device
    }
  | { type: 'part'; name: string; screens: string[] }
  | { type: 'plan'; screens: string[]; takes_of?: string }
  | { type: 'drawing'; screen: string; id: string | null; device: Device; take_of: string | null }
  | {
      type: 'screen'
      id: string
      screen: string
      note: string
      shot: string
      height: number
      device: Device
      take_of: string | null
      problems: number
    }
  | { type: 'fixed'; id: string; screen: string; before: string; after: string; height: number; what: string[] }
  | { type: 'edited'; id: string; screen: string; note: string; before: string; after: string; height: number }
  | { type: 'stitched'; id: string; screen: string; what: string[] }
  | { type: 'tried'; steps: string[] }
  | { type: 'looked'; screens: string[]; device: string; problems: string[] }
  | { type: 'not_drawn'; screen: string; text: string }
  | { type: 'renamed'; id: string; before: string; screen: string }
  | { type: 'removed'; id: string; screen: string }
  | { type: 'rule'; text: string }
  | { type: 'question'; kind: 'directions' | 'choice' | 'limit'; text: string; options: Option[] }
  | { type: 'answered'; text: string; choice: number | null }
  | { type: 'steer'; text: string }
  | { type: 'done'; text: string; guesses: Guess[]; next: string[]; dead?: { screen: string; label: string }[] }
  | { type: 'finished'; spent: number }
  | { type: 'stopped'; spent: number }
  | { type: 'failed'; spent: number; text: string }
)

export type RunState = 'running' | 'asking' | 'finished' | 'stopped' | 'failed'

export interface Run {
  id: string
  prompt: string
  asked: Ask
  state: RunState
  model: string
  spent: number
  started_at: string
  events: RunEvent[]
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let answer: Response
  try {
    answer = await fetch(`${BASE}${path}`, {
      method,
      headers: body === undefined || body instanceof Blob ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : body instanceof Blob ? body : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, "The backend isn't answering. Is it running?")
  }
  if (!answer.ok) {
    const told = (await answer.json().catch(() => null)) as { detail?: unknown } | null
    throw new ApiError(answer.status, typeof told?.detail === 'string' ? told.detail : `That didn't work (${answer.status}).`)
  }
  return (answer.status === 204 ? undefined : await answer.json()) as T
}

const get = <T>(path: string) => request<T>('GET', path)
const post = <T>(path: string, body?: unknown) => request<T>('POST', path, body)
const put = <T>(path: string, body: unknown) => request<T>('PUT', path, body)
const patch = <T>(path: string, body: unknown) => request<T>('PATCH', path, body)
const remove = <T>(path: string) => request<T>('DELETE', path)

export const url = (path: string): string => `${BASE}${path}`
export const shotUrl = (shot: string): string => url(`/api/shots/${shot}`)
export const fileUrl = (name: string): string => url(`/api/files/${name}`)

export function socketUrl(path: string): string {
  if (WS) return `${WS}${path}`
  if (BASE) return `${BASE.replace(/^http/, 'ws')}${path}`
  return `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}${path}`
}

export const starters = {
  list: () => get<Starter[]>('/api/starters'),
  open: (id: string) => post<Project>(`/api/starters/${id}`, {}),
}

export const projects = {
  list: () => get<ProjectCard[]>('/api/projects'),
  create: (device: Device) => post<Project>('/api/projects', { device }),
  get: (id: string) => get<Project>(`/api/projects/${id}`),
  rename: (id: string, name: string) => patch<Project>(`/api/projects/${id}`, { name }),
  remove: (id: string) => remove<void>(`/api/projects/${id}`),
  history: (id: string) => get<History>(`/api/projects/${id}/history`),
  undo: (id: string, redo: boolean) =>
    post<{ done: unknown; project: Project; history: History }>(`/api/projects/${id}/undo?redo=${redo}`),
  design: (id: string, change: DesignChange, what: string) =>
    put<Project & { moved: string[] }>(`/api/projects/${id}/design`, { change, what }),
  part: (id: string, name: string, code: string) =>
    put<Project & { trouble: string[] }>(`/api/projects/${id}/parts/${name}`, { code }),
  spots: (id: string, spots: Record<string, [number, number]>) => put<void>(`/api/projects/${id}/spots`, { spots }),
  /** What can be pressed and does nothing. */
  dead: (id: string) => get<{ screen: string; label: string; why: string }[]>(`/api/projects/${id}/dead`),
  appUrl: (id: string, start = '') => url(`/api/projects/${id}/app?start=${encodeURIComponent(start)}`),
  filesUrl: (id: string) => url(`/api/projects/${id}/export/files`),
  /** The whole app in one file, and what couldn't be put in it. */
  pack: async (id: string): Promise<{ file: Blob; missing: string }> => {
    const answer = await fetch(url(`/api/projects/${id}/export`)).catch(() => null)
    if (!answer?.ok) throw new ApiError(answer?.status ?? 0, "The file couldn't be made. Try again in a moment.")
    return { file: await answer.blob(), missing: decodeURIComponent(answer.headers.get('X-Missing') ?? '') }
  },
}

export const screens = {
  get: (project: string, id: string) => get<Screen & { short: string }>(`/api/projects/${project}/screens/${id}`),
  change: (project: string, id: string, change: { name?: string; code?: string; note?: string }) =>
    patch<Screen & { trouble: string[] }>(`/api/projects/${project}/screens/${id}`, change),
  look: (project: string, id: string) => post<Screen>(`/api/projects/${project}/screens/${id}/look`),
  remove: (project: string, id: string) => remove<Project>(`/api/projects/${project}/screens/${id}`),
  keep: (project: string, id: string) => post<Project>(`/api/projects/${project}/screens/${id}/keep`),
  versions: (project: string, id: string) => get<Version[]>(`/api/projects/${project}/screens/${id}/versions`),
  bringBack: (project: string, id: string, version: string) =>
    post<Screen>(`/api/projects/${project}/screens/${id}/versions/${version}`),
}

export const runs = {
  list: (project: string) => get<Run[]>(`/api/projects/${project}/runs`),
  start: (project: string, ask: Ask) => post<{ id: string }>(`/api/projects/${project}/runs`, ask),
  say: (run: string, text: string, choice: number | null = null) =>
    post<void>(`/api/runs/${run}/say`, { text, choice }),
  stop: (run: string) => post<void>(`/api/runs/${run}/stop`),
}

export const library = {
  looks: () => get<Look[]>('/api/looks'),
  brands: () => get<Brand[]>('/api/design-systems'),
  blocks: () => get<Block[]>('/api/kit'),
  blockUrl: (name: string, look: string) => url(`/api/kit/${name}?look=${look}`),
}

export const settings = {
  get: () => get<Record<string, string>>('/api/settings'),
  set: (key: string, value: string) => put<void>(`/api/settings/${key}`, { value }),
  models: () => get<Models>('/api/models'),
  checkKey: (provider: string, key: string) =>
    post<{ ok: boolean; error?: string }>('/api/models/check-key', { provider, key }),
  servers: () => get<Server[]>('/api/models/servers'),
  addServer: (address: string, key: string) => post<Kept>('/api/models/servers', { url: address, key }),
  moveOllama: (address: string) => put<Kept>('/api/models/servers/ollama', { url: address }),
  removeServer: (id: string) => remove<void>(`/api/models/servers/${id}`),
  rules: (project = '') => get<Rule[]>(`/api/rules?project_id=${project}`),
  addRule: (text: string, project: string | null) => post<Rule>('/api/rules', { text, project_id: project }),
  removeRule: (id: string) => remove<void>(`/api/rules/${id}`),
  guides: () => get<Guide[]>('/api/skills'),
  addGuide: (guide: Pick<Guide, 'name' | 'description' | 'instructions'>) => post<Guide>('/api/skills', guide),
  changeGuide: (id: string, change: Partial<Guide>) => patch<Guide>(`/api/skills/${id}`, change),
  removeGuide: (id: string) => remove<void>(`/api/skills/${id}`),
}

export const attach = (picture: Blob) => post<{ name: string }>('/api/files', picture)
