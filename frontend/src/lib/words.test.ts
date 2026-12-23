import { describe, expect, it } from 'vitest'
import { ago, count, money, plainProblem } from './words'

describe('words', () => {
  it('says money the way people do', () => {
    expect([0, 0.004, 0.387, 12].map(money)).toEqual(['', 'under $0.01', '$0.39', '$12.00'])
  })

  it('reads times without a zone as UTC', () => {
    const at = new Date(Date.now() - 5 * 60_000).toISOString()
    expect(ago(at)).toBe('5 min ago')
    expect(ago(at.slice(0, 19).replace('T', ' '))).toBe('5 min ago')
    expect(ago('nonsense')).toBe('')
  })

  it('counts', () => {
    expect([count(1, 'step'), count(3, 'step')]).toEqual(['1 step', '3 steps'])
  })

  it('turns a measured problem into a sentence', () => {
    expect(plainProblem('[contrast] Hard to read, 2.1:1. At <p.text-muted> "Open until six" in <footer>')).toBe('Hard to read, 2.1:1: “Open until six”')
  })
})
