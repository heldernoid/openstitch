import type { Device, Screen } from './api'
import { DEVICES } from './words'

/** Screens are shown at half their size. */
export const SCALE = 0.5
const GAP = 90

export interface Placed {
  x: number
  y: number
  width: number
  height: number
}

export function sizeOf(device: Device, height: number): { width: number; height: number } {
  return { width: DEVICES[device].width * SCALE, height: Math.max(DEVICES[device].height, height) * SCALE }
}

export interface Item {
  id: string
  device: Device
  height: number
  x: number | null
  y: number | null
  takeOf: string | null
}

export const asItem = (s: Screen): Item => ({ id: s.id, device: s.device, height: s.height, x: s.x, y: s.y, takeOf: s.take_of })

/** Where everything goes: where somebody put it, or next in the row. Takes hang under what they're a take of. */
export function arrange(items: Item[]): Map<string, Placed> {
  const out = new Map<string, Placed>()
  for (const i of items) if (i.x !== null && i.y !== null) out.set(i.id, { x: i.x, y: i.y, ...sizeOf(i.device, i.height) })
  let next = out.size ? Math.max(...[...out.values()].map((p) => p.x + p.width)) + GAP : 0
  const top = out.size ? Math.min(...[...out.values()].map((p) => p.y)) : 0
  for (const i of items) {
    if (out.has(i.id) || i.takeOf) continue
    const size = sizeOf(i.device, i.height)
    out.set(i.id, { x: next, y: top, ...size })
    next += size.width + GAP
  }
  const under = new Map<string, number>()
  for (const i of items) {
    if (out.has(i.id)) continue
    const of = i.takeOf ? out.get(i.takeOf) : undefined
    const size = sizeOf(i.device, i.height)
    const along = under.get(i.takeOf ?? '') ?? of?.x ?? next
    out.set(i.id, { x: along, y: of ? of.y + of.height + GAP * 1.5 : top, ...size })
    under.set(i.takeOf ?? '', along + size.width + GAP)
  }
  return out
}

/** Which screens lead to each other, each pair once. */
export function seams(screens: Screen[], around: string | null): [string, string][] {
  const pairs = new Map<string, [string, string]>()
  for (const s of screens) {
    if (s.take_of) continue
    for (const link of s.links) {
      if (!link.to || link.to === s.id || (around && around !== s.id && around !== link.to)) continue
      const pair: [string, string] = s.id < link.to ? [s.id, link.to] : [link.to, s.id]
      pairs.set(pair.join(), pair)
    }
  }
  return [...pairs.values()]
}
