/** Changes by hand, made on the stored HTML. An element is found by its place in the tree. */

const PART = /^\s*(\/?)part:([a-z][a-z0-9-]*)\s*$/

export interface Edited {
  /** The whole screen, or only the shared part the element is in. */
  code: string
  part: string | null
}

function find(doc: Document, path: number[]): Element | null {
  let at: Element | null = doc.body
  for (const index of path) at = at?.children[index] ?? null
  return at === doc.body ? null : at
}

/** The shared part an element is in, as the comments around it. */
function partAround(element: Element): { name: string; open: Comment; close: Comment } | null {
  for (let level: Node | null = element; level && level.nodeName !== 'BODY'; level = level.parentNode) {
    for (let before = level.previousSibling; before; before = before.previousSibling) {
      const mark = before.nodeType === 8 ? PART.exec(before.nodeValue ?? '') : null
      if (!mark) continue
      if (mark[1]) break
      for (let after = level.nextSibling; after; after = after.nextSibling) {
        const end = after.nodeType === 8 ? PART.exec(after.nodeValue ?? '') : null
        if (end?.[1] && end[2] === mark[2]) return { name: mark[2], open: before as Comment, close: after as Comment }
      }
    }
  }
  return null
}

export function change(code: string, path: number[], how: (element: Element, doc: Document) => void): Edited | null {
  const doc = new DOMParser().parseFromString(code, 'text/html')
  const element = find(doc, path)
  if (!element) return null
  const part = partAround(element)
  how(element, doc)
  if (part) {
    const holder = doc.createElement('div')
    for (let node = part.open.nextSibling; node && node !== part.close; node = node.nextSibling) {
      holder.append(node.cloneNode(true))
    }
    holder.querySelectorAll('[aria-current]').forEach((e) => e.removeAttribute('aria-current'))
    return { code: holder.innerHTML.trim(), part: part.name }
  }
  return { code: `<!DOCTYPE html>\n${doc.documentElement.outerHTML}`, part: null }
}

/** Which classes say the same kind of thing, so a new one replaces the old one. */
const KINDS = {
  size: /^text-(?:xs|sm|base|lg|[2-9]?xl|\[\d[^\]]*\])$/,
  weight: /^font-(?:light|normal|medium|semibold|bold|extrabold|black)$/,
  align: /^text-(?:left|center|right|start|end)$/,
  ink: /^text-(?:background|surface|surface-alt|on-background|on-surface|muted|border|primary|on-primary|accent|on-accent|success|warning|error)(?:\/\d+)?$/,
  fill: /^bg-(?:background|surface|surface-alt|on-background|primary|accent|success|warning|error|transparent)(?:\/\d+)?$/,
  corners: /^rounded(?:-(?:none|sm|md|lg|xl|2xl|3xl|full))?$/,
  room: /^p-(?:\d+|px|\[[^\]]+\])$/,
} as const

export type Kind = keyof typeof KINDS

export function classOf(classes: string, kind: Kind): string {
  return classes.split(/\s+/).find((c) => KINDS[kind].test(c)) ?? ''
}

export function setClass(element: Element, kind: Kind, value: string): void {
  const kept = (element.getAttribute('class') ?? '').split(/\s+/).filter((c) => c && !KINDS[kind].test(c))
  // A size for wider windows would win over the one that was just chosen.
  const plain = kind === 'size' ? kept.filter((c) => !/^(?:sm|md|lg|xl|2xl):text-(?:xs|sm|base|lg|[2-9]?xl)$/.test(c)) : kept
  element.setAttribute('class', [...plain, value].filter(Boolean).join(' '))
}

export const SIZES = ['xs', 'sm', 'base', 'lg', 'xl', '2xl', '3xl', '4xl', '5xl', '6xl', '7xl', '8xl', '9xl'].map((s) => `text-${s}`)

export function nextSize(classes: string, step: 1 | -1): string {
  const wide = classes.split(/\s+/).map((c) => c.replace(/^(?:sm|md|lg|xl|2xl):/, ''))
  const at = Math.max(...wide.map((c) => SIZES.indexOf(c)))
  return SIZES[Math.min(SIZES.length - 1, Math.max(0, (at < 0 ? 2 : at) + step))]
}
