// Runs inside a drawn page and reports what a careful person would notice is wrong with it.
() => {
  const W = document.documentElement.clientWidth
  const found = []
  const add = (kind, text, el) => found.push({ kind, text, where: el ? where(el) : '' })

  function words(el, most = 48) {
    const t = (el.innerText || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim()
    return t.length > most ? t.slice(0, most) + '…' : t
  }
  function where(el) {
    const own = el.closest('section,nav,header,footer,aside,main,form,article,dialog')
    const label = words(el) ? `"${words(el)}"` : el.getAttribute('alt') || el.getAttribute('placeholder') || ''
    const cls = typeof el.className === 'string' ? el.className.trim().split(/\s+/).slice(0, 4).join('.') : ''
    const inside = own && own !== el ? ` in <${own.tagName.toLowerCase()}>` : ''
    return `<${el.tagName.toLowerCase()}${cls ? '.' + cls : ''}> ${label}${inside}`.trim()
  }
  function shown(el) {
    if (el.checkVisibility && !el.checkVisibility()) return false
    if (el.closest('.sr-only')) return false
    const r = el.getBoundingClientRect()
    if (r.width < 1 || r.height < 1) return false
    for (let e = el; e && e !== document.documentElement; e = e.parentElement) {
      const s = getComputedStyle(e)
      if (s.display === 'none' || s.visibility === 'hidden' || +s.opacity < 0.05) return false
    }
    return true
  }
  function scrolls(el) {
    for (let e = el.parentElement; e && e !== document.body; e = e.parentElement) {
      if (/auto|scroll|hidden|clip/.test(getComputedStyle(e).overflowX)) return true
    }
    return false
  }
  const parse = (c) => {
    const m = c.match(/rgba?\(([^)]+)\)/)
    if (!m) return null
    const p = m[1].split(/[ ,/]+/).filter(Boolean).map(parseFloat)
    return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]
  }
  const over = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])).concat(1)
  const lum = (c) => {
    const f = (v) => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])
  }
  // The colour behind an element, or null when a picture or gradient makes it a guess.
  function behind(el) {
    const layers = [], at = el.getBoundingClientRect()
    const x = (at.left + at.right) / 2, y = (at.top + at.bottom) / 2
    for (let e = el; e; e = e.parentElement) {
      const s = getComputedStyle(e), box = e.getBoundingClientRect()
      // A label can hang outside what it belongs to.
      if (e !== document.body && (x < box.left || x > box.right || y < box.top || y > box.bottom)) continue
      if (s.backgroundImage !== 'none') return null
      const c = parse(s.backgroundColor)
      if (c && c[3] > 0) { layers.push(c); if (c[3] === 1) break }
      if (e !== el && e.querySelector(':scope > img, :scope > picture, :scope > video, :scope > svg.absolute')) return null
      if (s.position === 'absolute' || s.position === 'fixed') {
        const r = e.getBoundingClientRect()
        const pics = [...document.querySelectorAll('img,video,canvas')]
        if (pics.some((p) => { const q = p.getBoundingClientRect(); return q.left < r.right && q.right > r.left && q.top < r.bottom && q.bottom > r.top })) return null
      }
    }
    let base = [255, 255, 255, 1]
    for (const c of layers.reverse()) base = over(c, base)
    return base
  }

  const all = [...document.body.querySelectorAll('*')].filter((e) => !/^(SCRIPT|STYLE|TEMPLATE|NOSCRIPT)$/.test(e.tagName))

  // Wider than the window
  const wide = document.documentElement.scrollWidth
  if (wide > W + 2) {
    const guilty = all.filter((e) => shown(e) && e.getBoundingClientRect().right > W + 2 && !scrolls(e))
    const worst = guilty.filter((e) => ![...e.children].some((c) => guilty.includes(c))).slice(0, 3)
    add('overflow', `The page is ${wide}px wide in a ${W}px window, so it scrolls sideways.`, worst[0])
    worst.slice(1).forEach((e) => add('overflow', 'This also sticks out on the right.', e))
  }

  // Text: faint, tiny, cut off, on top of other text
  const texts = all.filter((e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) && shown(e))
  const faint = new Map()
  let tiny = 0, tinyEl = null
  for (const el of texts) {
    const s = getComputedStyle(el), size = parseFloat(s.fontSize)
    if (el.classList.contains('icon')) {
      if (el.scrollWidth > size * 1.8) add('icon', `There is no icon called "${el.textContent.trim()}", so its name shows as text.`, el)
      continue
    }
    if (size < 11) { tiny++; tinyEl = tinyEl || el }
    const off = el.closest('[disabled],[aria-disabled="true"],[aria-hidden="true"]')
    const front = parse(s.color), back = off ? null : behind(el)
    if (front && back) {
      const a = lum(over(front, back)), b = lum(back)
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
      const big = size >= 24 || (size >= 18.6 && +s.fontWeight >= 700)
      if (ratio < (big ? 3 : 4.5)) {
        const key = s.color + back.join()
        const was = faint.get(key)
        if (was) was.n++
        else faint.set(key, { n: 1, el, ratio, need: big ? 3 : 4.5 })
      }
    }
    const hides = /hidden|clip/.test(s.overflowX + s.overflowY)
    if (hides && s.textOverflow !== 'ellipsis' && s.webkitLineClamp === 'none' && !el.classList.contains('sr-only')) {
      if (el.scrollWidth > el.clientWidth + 4 || el.scrollHeight > el.clientHeight + 6) add('cut', 'The words are cut off by their box.', el)
    }
  }
  ;[...faint.values()].sort((a, b) => b.n - a.n).slice(0, 4).forEach((f) =>
    add('contrast', `Hard to read: contrast is ${f.ratio.toFixed(1)}:1 and needs ${f.need}:1${f.n > 1 ? `, in ${f.n} places` : ''}.`, f.el))
  if (tiny) add('tiny', `${tiny === 1 ? 'Text is' : `${tiny} pieces of text are`} smaller than 11px.`, tinyEl)

  const boxes = texts.slice(0, 500).filter((e) => !e.closest('[class*="sticky"],[class*="fixed"]')).map((el) => {
    const range = document.createRange(); range.selectNodeContents(el)
    // The letters are shorter than the box they're set in, so big tight type doesn't really touch.
    const r = range.getBoundingClientRect(), size = parseFloat(getComputedStyle(el).fontSize)
    const pad = Math.max(0, (Math.min(r.height, size * 1.6) - size * 0.8) / 2)
    return { el, r: { left: r.left, right: r.right, top: r.top + pad, bottom: r.bottom - pad, width: r.width, height: r.height - 2 * pad } }
  }).filter((b) => b.r.width > 2 && b.r.height > 2 && !scrolls(b.el))
  let piled = 0
  for (let i = 0; i < boxes.length && piled < 4; i++) for (let j = i + 1; j < boxes.length && piled < 4; j++) {
    const a = boxes[i], b = boxes[j]
    if (a.el.contains(b.el) || b.el.contains(a.el)) continue
    const w = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left)
    const h = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top)
    if (w > 6 && h > 6 && w * h > 0.3 * Math.min(a.r.width * a.r.height, b.r.width * b.r.height)) {
      piled++; add('overlap', `These words sit on top of ${where(b.el)}.`, a.el)
    }
  }

  // Pictures and things to press
  for (const img of document.images) {
    if (shown(img) && img.complete && !img.naturalWidth) add('picture', `A picture didn't load${img.dataset.photo ? ` ("${img.dataset.photo}")` : ''}.`, img)
    else if (!img.hasAttribute('alt')) add('name', 'A picture has no alt text.', img)
  }
  let small = 0, smallEl = null
  const need = W < 600 ? 40 : 24
  for (const el of document.querySelectorAll('button,a[href],a[data-goto],[role=button],input:not([type=hidden]),select')) {
    if (!shown(el)) continue
    const r = el.getBoundingClientRect(), label = el.closest('label')
    const inText = el.tagName === 'A' && getComputedStyle(el).display === 'inline'
    if (!inText && !label && r.height < need - 1) { small++; smallEl = smallEl || el }
    const named = words(el) || el.getAttribute('aria-label') || el.getAttribute('title') || el.getAttribute('placeholder') || label || (el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`)) || el.querySelector('img[alt]:not([alt=""])')
    const onlyIcon = el.querySelector('.icon') && words(el) === (el.querySelector('.icon').textContent || '').trim() && !el.getAttribute('aria-label')
    if (!named || onlyIcon) add('name', 'This has no name for people using a screen reader. Add aria-label.', el)
  }
  if (small) add('press', `${small === 1 ? 'Something to press is' : `${small} things to press are`} under ${need}px tall.`, smallEl)

  const seen = new Set()
  const problems = found.filter((f) => { const k = f.kind + f.text + f.where; if (seen.has(k)) return false; seen.add(k); return true })
  return {
    problems: problems.slice(0, 14),
    height: Math.ceil(Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)),
    words: (document.body.innerText || '').trim().length,
  }
}
