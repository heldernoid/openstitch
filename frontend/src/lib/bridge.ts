/** Screens run in an iframe without our origin, so they can't touch the app. This is how the two talk. */

export type FrameMode = 'still' | 'point' | 'play'

export interface PointedElement {
  path: number[]
  tag: string
  html: string
  text: string
  /** Only words inside, so they can be edited as words. */
  words: boolean
  classes: string
  goto: string | null
  photo: string | null
  rect: { left: number; top: number; width: number; height: number }
}

export type FrameMessage =
  | { type: 'height'; height: number }
  | { type: 'hover'; rect: PointedElement['rect'] | null; name: string }
  | { type: 'point'; element: PointedElement }
  | { type: 'go'; to: string }
  | { type: 'key'; key: string }
  | { type: 'wheel'; dx: number; dy: number; zoom: boolean; x: number; y: number }

export type FrameOrder =
  | { type: 'mode'; mode: FrameMode }
  | { type: 'body'; html: string }
  | { type: 'vars'; vars: Record<string, string> }
  | { type: 'outline'; path: number[] | null }

const SCRIPT = `<script data-openstitch>
(() => {
  let mode = 'still', chosen = null;
  const tell = (m) => parent.postMessage({ openstitch: m }, '*');
  const NAMES = { a: 'Link', button: 'Button', img: 'Picture', h1: 'Heading', h2: 'Heading', h3: 'Heading', p: 'Text',
    nav: 'Navigation', footer: 'Footer', header: 'Header', section: 'Section', li: 'Item', ul: 'List', table: 'Table',
    form: 'Form', input: 'Field', svg: 'Drawing', article: 'Card', aside: 'Side', main: 'Page' };
  const nameOf = (e) => NAMES[e.tagName.toLowerCase()] || (e.classList.contains('icon') ? 'Icon' : 'Group');
  const usable = (e) => {
    if (!(e instanceof Element) || e === document.documentElement) return null;
    const svg = e.closest('svg');
    if (svg) e = svg;
    return e === document.body ? null : e;
  };
  const rectOf = (e) => {
    const r = e.getBoundingClientRect();
    return { left: r.left + scrollX, top: r.top + scrollY, width: r.width, height: r.height };
  };
  const pathOf = (e) => {
    const path = [];
    for (; e && e !== document.body; e = e.parentElement) path.unshift([...e.parentElement.children].indexOf(e));
    return path;
  };
  const at = (path) => (path || []).reduce((e, i) => e && e.children[i], document.body);
  const say = (e) => {
    const link = e.closest('[data-goto]');
    const words = e.children.length === 0 && !!e.textContent.trim() && !e.classList.contains('icon');
    tell({ type: 'point', element: {
      path: pathOf(e), tag: e.tagName.toLowerCase(), html: e.outerHTML.slice(0, 4000),
      text: e.textContent.replace(/\\s+/g, ' ').trim().slice(0, 300), words,
      classes: e.getAttribute('class') || '', goto: link ? link.dataset.goto : null,
      photo: e.getAttribute('data-photo'), rect: rectOf(e) } });
  };
  addEventListener('message', (event) => {
    const m = event.source === parent && event.data && event.data.openstitch;
    if (!m) return;
    if (m.type === 'mode') { mode = m.mode; document.documentElement.style.cursor = mode === 'point' ? 'crosshair' : ''; }
    if (m.type === 'body') {
      const next = new DOMParser().parseFromString(m.html, 'text/html').body;
      document.body.className = next.className;
      document.body.innerHTML = next.innerHTML;
    }
    if (m.type === 'vars') for (const k in m.vars) document.documentElement.style.setProperty(k, m.vars[k]);
    if (m.type === 'outline') { chosen = m.path; const e = chosen && at(chosen); if (e && e !== document.body) say(e); }
  });
  addEventListener('mousemove', (event) => {
    if (mode !== 'point') return;
    const e = usable(event.target);
    tell({ type: 'hover', rect: e && rectOf(e), name: e ? nameOf(e) : '' });
  }, true);
  document.addEventListener('mouseleave', () => tell({ type: 'hover', rect: null, name: '' }));
  addEventListener('click', (event) => {
    const target = event.target instanceof Element ? event.target : null;
    if (mode === 'point') {
      event.preventDefault(); event.stopPropagation();
      const e = usable(target);
      if (e) say(e);
      return;
    }
    const link = target && target.closest('[data-goto]');
    if (link) { event.preventDefault(); tell({ type: 'go', to: link.dataset.goto }); return; }
    const a = target && target.closest('a[href]');
    if (a) {
      const href = a.getAttribute('href');
      event.preventDefault();
      if (href.length > 1 && href[0] === '#') document.getElementById(href.slice(1))?.scrollIntoView({ behavior: 'smooth' });
    }
  }, true);
  addEventListener('submit', (event) => {
    event.preventDefault();
    const button = event.submitter && event.submitter.closest('[data-goto]');
    if (button) tell({ type: 'go', to: button.dataset.goto });
  }, true);
  addEventListener('wheel', (event) => {
    if (mode !== 'point') return;
    event.preventDefault();
    tell({ type: 'wheel', dx: event.deltaX, dy: event.deltaY, zoom: event.ctrlKey || event.metaKey, x: event.clientX, y: event.clientY });
  }, { passive: false });
  addEventListener('keydown', (event) => { if (event.key === 'Escape') tell({ type: 'key', key: 'Escape' }); });
  const measure = () => tell({ type: 'height', height: Math.ceil(document.body.getBoundingClientRect().height) });
  addEventListener('DOMContentLoaded', () => { new ResizeObserver(measure).observe(document.body); measure(); });
})();
</script>`

/** A stored screen, able to talk. `tall` is the window height a full-height section should take. */
export function withBridge(code: string, tall?: number): string {
  const head = SCRIPT + (tall ? `<style>:root{--screen:${tall}px}body{overflow:hidden}</style>` : '')
  return code.includes('</head>') ? code.replace('</head>', () => `${head}</head>`) : head + code
}

/** Only messages from this very frame count. */
export function heardFrom(event: MessageEvent, frame: HTMLIFrameElement | null): FrameMessage | null {
  if (!frame || event.source !== frame.contentWindow) return null
  const data = event.data as { openstitch?: FrameMessage } | null
  return data?.openstitch ?? null
}

export function order(frame: HTMLIFrameElement | null, message: FrameOrder): void {
  frame?.contentWindow?.postMessage({ openstitch: message }, '*')
}
