import { describe, expect, it } from 'vitest'
import type { Screen } from './api'
import { arrange, seams, type Item } from './layout'

const item = (id: string, more: Partial<Item> = {}): Item => ({ id, device: 'phone', height: 900, x: null, y: null, takeOf: null, ...more })
const screen = (id: string, to: (string | null)[], take_of: string | null = null) =>
  ({ id, name: id, take_of, links: to.map((t) => ({ label: 'x', to: t })) }) as unknown as Screen

describe('arrange', () => {
  it('puts new screens next to each other, in order', () => {
    const spots = arrange([item('a'), item('b'), item('c')])
    expect(spots.get('a')).toMatchObject({ x: 0, y: 0, width: 195, height: 450 })
    expect(spots.get('b')!.x).toBeGreaterThan(195)
    expect(spots.get('c')!.x - spots.get('b')!.x).toBe(spots.get('b')!.x)
  })

  it('keeps what somebody moved, and goes on to the right of it', () => {
    const spots = arrange([item('a', { x: 400, y: 80 }), item('b')])
    expect(spots.get('a')).toMatchObject({ x: 400, y: 80 })
    expect(spots.get('b')!.x).toBeGreaterThan(400 + 195)
    expect(spots.get('b')!.y).toBe(80)
  })

  it('hangs takes under the screen they are a take of, side by side', () => {
    const spots = arrange([item('a'), item('b'), item('b2', { takeOf: 'b' }), item('b3', { takeOf: 'b' })])
    expect(spots.get('b2')!.x).toBe(spots.get('b')!.x)
    expect(spots.get('b2')!.y).toBeGreaterThan(450)
    expect(spots.get('b3')!.x).toBeGreaterThan(spots.get('b2')!.x)
    expect(spots.get('b3')!.y).toBe(spots.get('b2')!.y)
  })

  it('never makes a sheet shorter than the device', () => {
    expect(arrange([item('a', { height: 0 })]).get('a')!.height).toBe(422)
  })
})

describe('seams', () => {
  const all = [screen('a', ['b', 'b', null, 'a']), screen('b', ['a', 'c']), screen('c', []), screen('t', ['a'], 'b')]

  it('joins two screens once, whichever way the links go', () => {
    expect(seams(all, null)).toEqual([
      ['a', 'b'],
      ['b', 'c'],
    ])
  })

  it('shows only those of the chosen screen', () => {
    expect(seams(all, 'c')).toEqual([['b', 'c']])
  })
})
