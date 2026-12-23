import { beforeEach, describe, expect, it, vi } from 'vitest'
import { THEMES, contrast, firstTheme, tokensOf } from './themes'

const PAIRS: [string, string[]][] = [
  ['--text', ['--bg-app', '--bg-surface', '--bg-subtle', '--bg-canvas']],
  ['--text-secondary', ['--bg-app', '--bg-surface', '--bg-subtle', '--bg-canvas']],
  ['--text-muted', ['--bg-app', '--bg-surface', '--bg-subtle']],
  ['--text-inverse', ['--primary', '--primary-hover', '--you', '--agent']],
  ['--you', ['--bg-app', '--bg-surface', '--you-soft']],
  ['--agent', ['--bg-app', '--bg-surface', '--agent-soft']],
  ['--text', ['--you-soft', '--agent-soft']],
  ['--good', ['--bg-surface']],
  ['--warn', ['--bg-surface']],
]

describe('every theme', () => {
  it.each(THEMES)('$name is easy to read', (theme) => {
    const t = tokensOf(theme)
    const weak = PAIRS.flatMap(([ink, papers]) =>
      papers.filter((p) => contrast(t[ink], t[p]) < 4.5).map((p) => `${ink} on ${p} is ${contrast(t[ink], t[p]).toFixed(2)}`),
    )
    expect(weak).toEqual([])
  })

  it('has its own name, and sets the same colours as the others', () => {
    expect(new Set(THEMES.map((t) => t.id)).size).toBe(THEMES.length)
    const names = Object.keys(tokensOf(THEMES[0])).sort()
    for (const t of THEMES) expect(Object.keys(tokensOf(t)).sort()).toEqual(names)
  })
})

describe('the first theme', () => {
  let kept: string | null
  let dark: boolean
  beforeEach(() => {
    kept = null
    dark = false
    vi.stubGlobal('localStorage', { getItem: () => kept })
    vi.stubGlobal('window', { matchMedia: () => ({ matches: dark }) })
  })

  it('follows the computer until one is chosen', () => {
    expect(firstTheme()).toBe('daybreak')
    dark = true
    expect(firstTheme()).toBe('nightfall')
    kept = 'lagoon'
    expect(firstTheme()).toBe('lagoon')
  })

  it('knows what was chosen before there were themes, and forgets one that is gone', () => {
    kept = 'dark'
    expect(firstTheme()).toBe('nightfall')
    kept = 'no-such-theme'
    expect(firstTheme()).toBe('daybreak')
  })
})
