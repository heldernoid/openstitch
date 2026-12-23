import { describe, expect, it } from 'vitest'
import { classOf, nextSize, setClass } from './edit'

function element(classes: string) {
  let now = classes
  return {
    getAttribute: () => now,
    setAttribute: (_: string, value: string) => {
      now = value
    },
    get className() {
      return now
    },
    set className(value: string) {
      now = value
    },
  } as unknown as Element
}

describe('changing one thing about an element', () => {
  it('knows a colour from a size', () => {
    expect(classOf('text-primary text-2xl text-center', 'size')).toBe('text-2xl')
    expect(classOf('text-primary text-2xl text-center', 'ink')).toBe('text-primary')
    expect(classOf('text-primary text-2xl text-center', 'align')).toBe('text-center')
  })

  it('replaces only the class of the same kind', () => {
    const e = element('text-lg font-bold text-muted md:text-5xl')
    setClass(e, 'ink', 'text-accent')
    const now = (e.getAttribute('class') ?? '').split(' ')
    expect(now).toContain('text-accent')
    expect(now).not.toContain('text-muted')
    expect(now).toEqual(expect.arrayContaining(['text-lg', 'font-bold', 'md:text-5xl']))
  })

  it('goes one size up or down, and stops at the ends', () => {
    expect(nextSize('text-lg', 1)).toBe('text-xl')
    expect(nextSize('text-lg', -1)).toBe('text-base')
    expect(nextSize('text-9xl', 1)).toBe('text-9xl')
    expect(nextSize('text-xs', -1)).toBe('text-xs')
  })
})
