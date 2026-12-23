import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { RunEvent } from '../lib/api'
import { useRuns, waiting } from './run'

vi.hoisted(() => {
  Object.assign(globalThis, { localStorage: { getItem: () => 'light', setItem: () => undefined } })
})

class Socket {
  static last: Socket
  static all = 0
  onmessage?: (m: { data: string }) => void
  onclose?: () => void
  constructor(public url: string) {
    Socket.last = this
    Socket.all += 1
  }
  close() {}
  tell(...events: RunEvent[]) {
    for (const e of events) this.onmessage?.({ data: JSON.stringify(e) })
  }
}

const drawing = (screen: string): RunEvent => ({ type: 'drawing', screen, id: null, device: 'phone', take_of: null })
const now = () => useRuns.getState()

describe('a run, as it comes in', () => {
  beforeEach(async () => {
    Socket.all = 0
    vi.stubGlobal('WebSocket', Socket)
    vi.stubGlobal('window', { location: { protocol: 'http:', host: 'localhost' } })
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve(
          new Response(JSON.stringify([{ id: 'r', prompt: 'A shop', asked: {}, state: 'running', model: '', spent: 0, started_at: '', events: [] }]), {
            headers: { 'content-type': 'application/json' },
          }),
        ),
      ),
    )
    await now().load('p')
  })
  afterEach(() => {
    now().close()
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('goes on with a run that was already going', () => {
    expect(now().live).toBe('r')
    expect(Socket.last.url).toContain('/ws/runs/r?after=0')
  })

  it('builds up a screen from pieces, also when a piece is drawn again', () => {
    Socket.last.tell(
      drawing('Shop'),
      { type: 'ink', screen: 'Shop', from: 0, code: '<h1>Shpo' },
      { type: 'ink', screen: 'Shop', from: 6, code: 'op</h1>' },
    )
    expect(now().drawing.Shop.code).toBe('<h1>Shop</h1>')
  })

  it('keeps an event once, even when it comes twice', () => {
    const said: RunEvent = { type: 'said', text: 'Hello', seq: 4 }
    Socket.last.tell(said, said)
    expect(now().runs[0].events).toHaveLength(1)
  })

  it('waits for an answer to a question, and not after it', () => {
    Socket.last.tell({ type: 'question', kind: 'choice', text: 'Which?', options: [], seq: 1 } as RunEvent)
    expect(waiting(now().runs[0])?.text).toBe('Which?')
    Socket.last.tell({ type: 'answered', text: 'This', choice: null, seq: 2 } as RunEvent)
    expect(waiting(now().runs[0])).toBeNull()
  })

  it('connects again where it was, when the connection breaks', () => {
    vi.useFakeTimers()
    Socket.last.tell({ type: 'said', text: 'One', seq: 7 })
    Socket.last.onclose?.()
    vi.advanceTimersByTime(600)
    expect(Socket.all).toBe(2)
    expect(Socket.last.url).toContain('after=7')
  })

  it('is over when it is over', () => {
    Socket.last.tell(drawing('Shop'), { type: 'finished', spent: 0.2, seq: 9 } as RunEvent)
    expect(now()).toMatchObject({ live: null, doing: '', drawing: {} })
    expect(now().runs[0]).toMatchObject({ state: 'finished', spent: 0.2 })
  })
})
