export function ago(at: string): string {
  const seconds = (Date.now() - new Date(/Z|[+-]\d\d:\d\d$/.test(at) ? at : `${at.replace(' ', 'T')}Z`).getTime()) / 1000
  if (Number.isNaN(seconds)) return ''
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`
  if (seconds < 86_400) return `${Math.floor(seconds / 3600)} h ago`
  if (seconds < 7 * 86_400) return `${Math.floor(seconds / 86_400)} d ago`
  return new Date(at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}

export function money(dollars: number): string {
  if (!dollars) return ''
  return dollars < 0.01 ? 'under $0.01' : `$${dollars.toFixed(2)}`
}

export function count(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`
}

/** "[contrast] Hard to read… At <p> …" as a person would want it. */
export function plainProblem(problem: string): string {
  const text = problem.replace(/^\[\w+\] /, '')
  const quoted = /\sAt <.*?"([^"]{2,60})"/.exec(text)?.[1]
  return text.split(' At <')[0].replace(/[.\s]+$/, '') + (quoted ? `: “${quoted}”` : '')
}

export const DEVICES = {
  desktop: { label: 'Desktop', width: 1280, height: 800 },
  tablet: { label: 'Tablet', width: 820, height: 1180 },
  phone: { label: 'Phone', width: 390, height: 844 },
} as const
