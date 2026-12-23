/*
 * Makes drawn screens work. No libraries.
 *
 * What a screen can do is written on its elements, as data-… attributes, so a small model can write it
 * and a person can read it. Lists are shared by all screens: what's added on one is there on the others.
 */
(() => {
  'use strict'
  const app = document.getElementById('app')
  const all = (root, what) => [...root.querySelectorAll(what)]
  const text = (e) => (e ? e.textContent.replace(/\s+/g, ' ').trim() : '')
  const same = (a, b) => String(a).trim().toLowerCase() === String(b).trim().toLowerCase()
  const slug = (name) => name.toLowerCase().normalize('NFKD').replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '') || 'screen'
  const inFrame = window.top !== window
  // The browser's own back button works too, where a page is allowed to use it.
  const steps = !inFrame && (() => {
    try {
      history.replaceState({ at: 0 }, '')
      return true
    } catch {
      return false
    }
  })()

  const screens = all(document, 'template[data-screen]').map((t) => ({ name: t.dataset.screen, template: t, root: null, scroll: 0 }))
  const screenOf = (name) => (same(name, 'start') && !screens.some((s) => same(s.name, 'start')) && first()) || screens.find((s) => same(s.name, name) || slug(s.name) === slug(name || ''))
  const first = () => screenNamed(app.dataset.first) || screens[0]
  const screenNamed = (name) => screens.find((s) => same(s.name, name))
  let now = null
  let passed = null
  let past = []
  const errors = []
  const listeners = []

  // ── What's remembered ──────────────────────────────────────────────────────

  const place = `openstitch:${app.dataset.app || document.title}`
  let lists = new Map()
  let changes = []

  function keep() {
    try { localStorage.setItem(place, JSON.stringify(changes.slice(-400))) } catch { /* A sandbox has no memory. */ }
  }
  function recall() {
    try { return JSON.parse(localStorage.getItem(place) || '[]') } catch { return [] }
  }

  // ── Lists ──────────────────────────────────────────────────────────────────

  const itemsIn = (box) => [...box.children].filter((e) => !e.matches('template, [data-empty], [data-none], [data-fixed]'))
  const itemOf = (e) => {
    const marked = e.closest('[data-item]')
    if (marked) return marked
    const box = e.closest('[data-list]')
    return box ? itemsIn(box).find((i) => i.contains(e)) || null : null
  }

  function fieldsOf(item) {
    const out = {}
    const marked = [...(item.matches('[data-field], [data-show]') ? [item] : []), ...all(item, '[data-field], [data-show]')]
    for (const e of marked) {
      const name = e.dataset.field || e.dataset.show
      if (name in out) continue
      out[name] = e.matches('img') ? e.currentSrc || e.src : e.matches('input, select, textarea') ? e.value : text(e)
    }
    for (const [name, cell] of cellsOf(item)) out[name] ??= text(cell)
    if (item.dataset.tags) out.tags = item.dataset.tags
    return out
  }

  /** A table's cells go by the names of its columns. */
  function cellsOf(item) {
    if (!item.matches('tr')) return []
    const heads = all(item.closest('table') || item, 'thead th').map((h) => text(h).replace(/arrow_upward$/, '').trim())
    return heads.map((h, i) => [h, item.children[i]]).filter(([h, cell]) => h && cell)
  }

  const keyOf = (item) => item.dataset.key || keyFrom(fieldsOf(item)) || text(item.querySelector('h1, h2, h3, h4, strong, b')) || text(item.children[0]) || text(item).slice(0, 60)
  const keyFrom = (f) => f.key || f.name || f.title || f.text || Object.values(f)[0] || ''

  function write(e, value) {
    if (e.matches('img')) {
      e.hidden = !value
      if (value) e.src = value
    } else if (e.matches('input, select, textarea')) e.value = value
    else e.textContent = value
  }

  function fill(item, fields, fresh) {
    if (fresh) item.dataset.key = keyFrom(fields)
    if (fields.tags) item.dataset.tags = fields.tags
    for (const [name, cell] of cellsOf(item)) {
      if (name in fields || fresh) write(cell.querySelector('a, [data-field], span:not(:has(*))') || cell, fields[name] ?? '')
    }
    const cells = cellsOf(item).map(([, cell]) => cell)
    for (const e of [...(item.matches('[data-field]') ? [item] : []), ...all(item, '[data-field]')]) {
      const name = e.dataset.field
      if (cells.some((c) => c.contains(e)) && !(name in fields)) continue
      if (name in fields) write(e, fields[name])
      else if (fresh) write(e, /^(when|date|time)$/.test(name) ? clock() : name === 'qty' ? '1' : name === 'initial' ? (keyFrom(fields)[0] || '').toUpperCase() : '')
    }
  }

  const clock = () => new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

  /** The list as data. The first screen that shows it says what's in it to begin with. */
  function listOf(name) {
    if (lists.has(name)) return lists.get(name)
    const boxes = screens.map((s) => s.template.content.querySelector(`[data-list="${CSS.escape(name)}"]`)).filter(Boolean)
    const box = boxes.find((b) => !('mirror' in b.dataset)) || boxes[0]
    const items = !box || box.dataset.start === 'empty' ? [] : itemsIn(box).map((i) => ({ key: keyOf(i), fields: fieldsOf(i), done: isDone(i) }))
    const list = { items, shown: Boolean(box) }
    lists.set(name, list)
    return list
  }

  const isDone = (item) => item.matches('.is-done') || Boolean(item.querySelector('[data-done][aria-checked=true], [data-done][checked]'))

  function markDone(item, done) {
    item.classList.toggle('is-done', done)
    for (const e of all(item, '[data-done]')) {
      if (e.matches('input')) e.checked = done
      else {
        e.setAttribute('aria-checked', String(done))
        const icon = e.matches('.icon') ? e : e.querySelector('.icon')
        if (icon) icon.textContent = done ? 'check_circle' : 'radio_button_unchecked'
        if (icon) icon.classList.toggle('fill', done)
      }
    }
  }

  function prepare(box) {
    const items = itemsIn(box)
    const model = box.querySelector(':scope > template')
    box.sample = model ? model.content.firstElementChild : items[0]?.cloneNode(true)
    if (box.dataset.start === 'empty') items.forEach((i) => i.remove())
    if ('mirror' in box.dataset) {
      items.forEach((i) => i.remove())
      listOf(box.dataset.list).items.forEach((i) => put(box, i, true))
    }
  }

  function put(box, item, quietly) {
    if (!box.sample) return
    const made = box.sample.cloneNode(true)
    made.classList.remove('is-done')
    made.hidden = false
    if (box.dataset.new === 'first') box.prepend(made)
    else box.append(made)
    fill(made, item.fields, true)
    if (all(made, '[data-done]').length) markDone(made, item.done || false)
    if (!quietly) made.classList.add('is-new')
    if (!quietly && box.dataset.new !== 'first') box.scrollTo?.({ top: box.scrollHeight, behavior: 'smooth' })
  }

  const nodesOf = (box, key) => itemsIn(box).filter((i) => same(keyOf(i), key))

  /** One change to a list, on every screen that shows it. */
  function apply(change, root) {
    const boxes = (root ? [root] : screens.map((s) => s.root).filter(Boolean)).flatMap((r) => all(r, `[data-list="${CSS.escape(change.list)}"]`))
    for (const box of boxes) {
      if (change.do === 'move') {
        const to = root ? all(root, `[data-list="${CSS.escape(change.to)}"]`)[0] : null
        if (to) nodesOf(box, change.key).forEach((i) => to.append(i))
      }
      if (root && 'mirror' in box.dataset) continue
      if (change.do === 'add') put(box, change, Boolean(root))
      if (change.do === 'remove') nodesOf(box, change.key).forEach((i) => i.remove())
      if (change.do === 'set') nodesOf(box, change.key).forEach((i) => fill(i, change.fields))
      if (change.do === 'done') nodesOf(box, change.key).forEach((i) => markDone(i, change.done))
    }
  }

  function record(change) {
    const { items } = listOf(change.list)
    const at = items.findIndex((i) => same(i.key, change.key))
    if (change.do === 'add') items.push({ key: change.key, fields: { ...change.fields }, done: false })
    if (change.do === 'remove' && at >= 0) items.splice(at, 1)
    if (change.do === 'move' && at >= 0) listOf(change.to).items.push(...items.splice(at, 1))
    if (change.do === 'set' && at >= 0) Object.assign(items[at].fields, change.fields)
    if (change.do === 'done' && at >= 0) items[at].done = change.done
    changes.push(change)
  }

  function alter(change) {
    record(change)
    apply(change)
    keep()
    refresh()
    for (const heard of listeners) if (heard.list === change.list) heard.then(change)
  }

  function add(list, fields, merge) {
    const key = String(keyFrom(fields) || `${list} ${listOf(list).items.length + 1}`)
    const there = listOf(list).items.find((i) => same(i.key, key))
    if (there && merge) alter({ do: 'set', list, key, fields: { qty: String(number(there.fields.qty || '1') + number(fields.qty || '1')) } })
    else alter({ do: 'add', list, key: there ? `${key} ${Date.now() % 1000}` : key, fields: { ...fields, ...(there ? { key: `${key} ${Date.now() % 1000}` } : {}) } })
  }

  // ── Numbers ────────────────────────────────────────────────────────────────

  const NUMBER = /-?\d[\d.,'’\s\u00a0\u202f]*\d|-?\d/

  function number(words) {
    const found = NUMBER.exec(String(words))
    if (!found) return 0
    const raw = found[0].replace(/['’\s\u00a0\u202f]/g, '')
    const mark = /[.,](?=\d{1,2}$)/.exec(raw)
    return mark ? Number(`${raw.slice(0, mark.index).replace(/[.,]/g, '')}.${raw.slice(mark.index + 1)}`) : Number(raw.replace(/[.,]/g, ''))
  }

  /** The number written the way the drawing writes it: €1,250.00 or 1 250 kr. */
  function written(value, sample) {
    const found = NUMBER.exec(sample)
    if (!found) return String(value)
    const decimal = /([.,])(\d{1,2})$/.exec(found[0])
    const comma = decimal ? decimal[1] === ',' : /\.\d{3}/.test(found[0])
    const group = /\d([.,'’\s\u00a0\u202f])\d{3}(?:\D|$)/.exec(found[0])?.[1] ?? (comma ? '.' : ',')
    const [whole, rest] = Math.abs(value).toFixed(decimal ? decimal[2].length : value % 1 ? 2 : 0).split('.')
    const body = whole.replace(/\B(?=(\d{3})+(?!\d))/g, group) + (rest ? (comma ? ',' : '.') + rest : '')
    return sample.replace(found[0], (value < 0 ? '-' : '') + body)
  }

  // ── What follows from the lists ────────────────────────────────────────────

  function refresh() {
    for (const s of screens) if (s.root) settle(s.root)
  }

  /** A bag in the menu says how much is in it, whether or not somebody thought of that. */
  function badge(root) {
    if (!listOf('bag').shown) return
    for (const icon of all(root, 'header a .icon, nav a .icon, header button .icon')) {
      const e = icon.closest('a, button')
      if (!/^shopping_(bag|cart|basket)$/.test(text(icon)) || e.querySelector('[data-count]')) continue
      e.style.position = 'relative'
      e.insertAdjacentHTML('beforeend', '<span data-count="bag" data-badge class="badge">0</span>')
    }
  }

  function settle(root) {
    for (const e of all(root, '[data-count]')) {
      const [name, which] = e.dataset.count.split(':')
      const { items, shown } = listOf(name)
      e.first ??= shown ? 0 : number(text(e))
      const wanted = items.filter((i) => !which || (which === 'done') === i.done)
      const n = e.first + (which ? wanted.length : wanted.reduce((sum, i) => sum + (i.fields.qty ? number(i.fields.qty) : 1), 0))
      e.sample ??= NUMBER.test(text(e)) ? text(e) : '0'
      e.textContent = written(n, e.sample)
      if (e.matches('[data-badge]')) e.hidden = n === 0
    }
    for (const e of all(root, '[data-sum]')) {
      const [name, field = 'price'] = e.dataset.sum.split(':')
      e.sample ??= text(e)
      const added = e.dataset.plus === 'fees' ? all(e.closest('aside, form, section, main') || root, '[data-fee]').reduce((sum, f) => sum + number(text(f)), 0) : number(e.dataset.plus || '0')
      const total = listOf(name).items.reduce((sum, i) => sum + number(i.fields[field] || '0') * (i.fields.qty ? number(i.fields.qty) : 1), 0)
      e.textContent = written(total ? total + added : 0, e.sample)
    }
    for (const e of all(root, '[data-empty]')) e.hidden = listOf(e.dataset.empty).items.length > 0
    for (const e of all(root, '[data-filled]')) e.hidden = listOf(e.dataset.filled).items.length === 0
    for (const e of all(root, '[data-count-here]')) {
      const box = e.closest('section, article, li, div:has([data-drag])')?.querySelector('[data-drag], [data-list]')
      if (box) e.textContent = String(itemsIn(box).length)
    }
    for (const box of all(root, '[data-list]')) sift(root, box.dataset.list)
  }

  // ── Finding: filters, search and order ─────────────────────────────────────

  const valueOf = (e) => (e.dataset.value ?? (e.matches('input') ? (e.value !== 'on' && e.value) || text(e.closest('label')) : text(e))).trim()
  const everything = (value, e) => !value || value === '*' || same(value, 'all') || e.matches('[data-all]')

  const whole = (said, word) => new RegExp(`(?<![\\p{L}\\p{N}])${word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?![\\p{L}\\p{N}])`, 'u').test(said)

  function sift(root, name) {
    const boxes = all(root, `[data-list="${CSS.escape(name)}"]`)
    const groups = all(root, `[data-filters="${CSS.escape(name)}"]`).map((g) => {
      const on = g.matches('select')
        ? [g.selectedOptions[0]].filter((o) => o && o.index > 0).map((o) => o.value || o.text)
        : all(g, '[aria-pressed=true], [aria-selected=true], input:checked').filter((e) => !everything(valueOf(e), e)).map(valueOf)
      return on.map((v) => v.toLowerCase())
    })
    const words = all(root, `[data-search="${CSS.escape(name)}"]`).flatMap((e) => e.value.toLowerCase().split(/\s+/)).filter(Boolean)
    if (!groups.length && !words.length && !boxes.some((b) => b.sifted)) return
    let found = 0
    for (const box of boxes) {
      box.sifted = true
      for (const item of itemsIn(box)) {
        const tags = (item.dataset.tags || '').toLowerCase().split(/\s*,\s*/)
        const said = text(item).toLowerCase()
        const fits = 'any' in item.dataset || groups.every((g) => !g.length || g.some((v) => tags.includes(v) || (!item.dataset.tags || /\D/.test(v)) && whole(said, v))) && words.every((w) => said.includes(w) || tags.some((t) => t.includes(w)))
        item.hidden = !fits
        if (fits) found++
      }
    }
    for (const e of all(root, `[data-found="${CSS.escape(name)}"]`)) e.textContent = written(found, NUMBER.test(text(e)) ? text(e) : '0')
    for (const e of all(root, `[data-none="${CSS.escape(name)}"]`)) e.hidden = found > 0
  }

  /** Enter in a search with nothing beside it goes to the screen that has what's asked for. */
  function seek(words) {
    const wanted = words.toLowerCase().split(/\s+/).filter(Boolean)
    if (!wanted.length) return
    const has = (s) => all(s.template.content, '[data-list] > *, [data-item], ul > li, tbody > tr').some((i) => !i.closest('nav, footer, header') && wanted.every((w) => text(i).toLowerCase().includes(w)))
    const to = screens.find((s) => s !== now && has(s)) || screens.find((s) => s !== now && s.template.content.querySelector('input[type=search], [data-list]'))
    if (!to) return
    go(to.name)
    setTimeout(() => {
      const field = all(to.root, '[data-search]')[0]
      if (!field || !has(to)) return
      field.value = words
      sift(to.root, field.dataset.search)
    }, 60)
  }

  /** A search field nobody connected looks through whatever list is next to it. */
  function connectSearch(root) {
    for (const e of all(root, 'input[type=search]:not([data-search])')) {
      let near = e.parentElement
      while (near && !near.querySelector('[data-list], tbody, ul, ol')) near = near.parentElement
      const box = near?.querySelector('[data-list]') || all(near || root, 'tbody, ul, ol').find((b) => !b.closest('nav, footer') && b.children.length > 2)
      if (!box) continue
      box.dataset.list ||= `found-${all(root, '[data-list]').length}`
      e.dataset.search = box.dataset.list
    }
  }

  function order(control) {
    const [name, field] = control.dataset.sort.split(':')
    const down = control.getAttribute('aria-sort') === 'ascending'
    for (const e of all(now.root, `[data-sort^="${CSS.escape(name)}:"]`)) e.removeAttribute('aria-sort')
    control.setAttribute('aria-sort', down ? 'descending' : 'ascending')
    const at = [...(control.closest('tr')?.children || [])].indexOf(control.closest('th'))
    const value = (i) => (field && fieldsOf(i)[field]) || text(i.children[at]) || text(i)
    for (const box of all(now.root, `[data-list="${CSS.escape(name)}"]`)) {
      const items = itemsIn(box)
      const amounts = items.every((i) => NUMBER.test(value(i)) && !/^[\p{L}]{4,}/u.test(value(i)))
      items.sort((a, b) => (amounts ? number(value(a)) - number(value(b)) : value(a).localeCompare(value(b))) * (down ? -1 : 1))
      box.append(...items)
    }
  }

  // ── Showing and hiding ─────────────────────────────────────────────────────

  const targetOf = (id) => id && (now.root.querySelector(`#${CSS.escape(id)}`) || document.getElementById(id))
  const tabId = (e) => e.dataset.tab || e.getAttribute('aria-controls') || ''
  const panelOf = (root, id) => id && (root.querySelector(`[data-panel="${CSS.escape(id)}"]`) || root.querySelector(`[role=tabpanel]#${CSS.escape(id)}`))
  const tabsAround = (e) => all(e.closest('[data-tabs], [role=tablist]') || e.parentElement, '[data-tab], [role=tab]')

  function choose(tab) {
    for (const t of tabsAround(tab)) {
      const on = t === tab
      t.setAttribute('aria-selected', String(on))
      const panel = panelOf(now?.root || tab.getRootNode(), tabId(t))
      if (panel) panel.hidden = !on
    }
  }

  function open(id) {
    const e = targetOf(id)
    if (!e) return
    if (e.matches('dialog')) {
      if (e.open) return e.close()
      e.showModal()
    } else e.hidden = !e.hidden
    e.querySelector('[autofocus], input, textarea')?.focus()
  }

  /** What there is to say about an item that has no screen of its own. */
  function peek(e) {
    const item = itemOf(e) || e.closest('li, tr, article') || e
    const lines = cellsOf(item).map(([name, cell]) => [name, text(cell)])
    const words = []
    const walk = document.createTreeWalker(item, NodeFilter.SHOW_TEXT)
    while (walk.nextNode()) {
      const said = walk.currentNode.textContent.trim()
      if (said && !walk.currentNode.parentElement.closest('.icon, svg, button, template')) words.push(said)
    }
    if (!words.length) return
    const main = lines[0]?.[1] || text(item.querySelector('h1, h2, h3, h4, strong, b, [data-field=name], [data-field=title]')) || words[0]
    const box = document.createElement('dialog')
    box.className = 'peek'
    const add = (tag, said, parent = box) => parent.appendChild(Object.assign(document.createElement(tag), { textContent: said }))
    const photo = item.querySelector('img')
    if (photo) box.append(photo.cloneNode())
    add('h2', main)
    if (lines.length) {
      const list = add('dl', '')
      for (const [name, said] of lines.slice(1)) if (said) add('dt', name, list) && add('dd', said, list)
    } else for (const said of words) if (said !== main) add('p', said)
    const shut = add('button', 'close')
    shut.className = 'icon'
    shut.dataset.close = ''
    shut.setAttribute('aria-label', 'Close')
    box.addEventListener('close', () => box.remove())
    now.root.append(box)
    box.showModal()
  }

  function close(from) {
    const e = from.closest('dialog, [data-floating], [popover]') || all(now.root, '[data-floating]:not([hidden])')[0]
    if (e?.matches('dialog')) e.close()
    else if (e) e.hidden = true
  }

  function say(words) {
    let box = document.getElementById('say')
    if (!box) {
      box = Object.assign(document.createElement('div'), { id: 'say' })
      box.setAttribute('role', 'status')
      app.after(box)
    }
    const line = Object.assign(document.createElement('p'), { textContent: words })
    const host = document.querySelector('dialog[open]') || app.parentNode
    if (box.parentNode !== host) host.append(box)
    box.replaceChildren(line)
    setTimeout(() => line.remove(), 3200)
  }

  function press(e) {
    const on = e.getAttribute('aria-pressed') !== 'true'
    e.setAttribute('aria-pressed', String(on))
    all(e, '.icon').forEach((i) => i.classList.toggle('fill', on))
    const words = on ? e.dataset.on : e.dataset.off
    if (words !== undefined) {
      const holder = e.querySelector('[data-label]') || [...e.childNodes].reverse().find((n) => n.nodeType === 3 && n.textContent.trim()) || e
      holder.textContent = words
    }
    const amount = e.querySelector('[data-number]')
    if (amount) amount.textContent = written(number(text(amount)) + (on ? 1 : -1), text(amount))
  }

  function pick(e, group) {
    const many = group.dataset.pick === 'many'
    if (many && !everything(valueOf(e), e)) {
      e.setAttribute('aria-pressed', String(e.getAttribute('aria-pressed') !== 'true'))
      return
    }
    for (const other of all(group, 'button, [role=button], a, [role=option]')) other.setAttribute('aria-pressed', String(other === e))
    const shown = group.dataset.shows && now.root.querySelector(`[data-shown="${CSS.escape(group.dataset.shows)}"]`)
    if (shown) shown.textContent = valueOf(e)
  }

  function step(e) {
    const item = itemOf(e)
    const scope = item || e.closest('form, section, article, div:has([data-field=qty], [data-qty], input[type=number])') || now.root
    const at = scope.querySelector('[data-field=qty], [data-qty], input[type=number]')
    if (!at) return
    const value = number(at.matches('input') ? at.value : text(at)) + Number(e.dataset.step || 1)
    const box = item?.closest('[data-list]')
    if (box) {
      if (value < 1) alter({ do: 'remove', list: box.dataset.list, key: keyOf(item) })
      else alter({ do: 'set', list: box.dataset.list, key: keyOf(item), fields: { qty: String(value) } })
    } else write(at, String(Math.max(Number(e.dataset.min ?? at.min ?? 1) || 0, value)))
  }

  // ── Playing ────────────────────────────────────────────────────────────────

  let playing = null
  function play(e) {
    const on = e.getAttribute('aria-pressed') !== 'true'
    if (playing) {
      clearInterval(playing.timer)
      face(playing.button, false)
      const was = playing.button
      playing = null
      if (was === e) return
    }
    if (!on) return face(e, false)
    const root = e.closest('[data-player]') || now.root
    const bar = root.querySelector('[data-progress]')
    const label = root.querySelector('[data-now]')
    const shown = bar && label ? (seconds(text(label)) * 100) / parseFloat(bar.style.width) : 0
    const length = Number(e.dataset.play) || Math.round(shown) || 180
    if (shown) e.dataset.play = String(length)
    let at = label ? seconds(text(label)) : 0
    const move = (by) => {
      at = Math.max(0, at + by > length ? 0 : at + by)
      if (bar) bar.style.width = `${(100 * at) / length}%`
      if (label) label.textContent = `${Math.floor(at / 60)}:${String(Math.floor(at % 60)).padStart(2, '0')}`
    }
    face(e, true)
    playing = { button: e, move, timer: setInterval(() => move(0.5), 500) }
  }
  const seconds = (said) => said.split(':').reduce((sum, part) => sum * 60 + Number(part), 0) || 0

  function jump(e) {
    const button = (e.closest('[data-player]') || now.root).querySelector('[data-play]')
    if (!button) return
    const was = playing?.button === button
    if (!was) play(button)
    playing?.move(Number(e.dataset.seek))
    if (!was) play(button)
  }
  function face(e, on) {
    e.setAttribute('aria-pressed', String(on))
    const icon = e.matches('.icon') ? e : e.querySelector('.icon')
    if (icon) icon.textContent = on ? icon.textContent.replace('play_arrow', 'pause').replace('play_circle', 'pause_circle') : icon.textContent.replace('pause_circle', 'play_circle').replace(/^pause$/, 'play_arrow')
  }

  // ── Going somewhere ────────────────────────────────────────────────────────

  function mount(screen) {
    if (screen.root) return screen.root
    const root = document.createElement('div')
    root.className = `screen ${screen.template.dataset.class || ''}`
    root.append(document.importNode(screen.template.content, true))
    const scripts = all(root, 'script')
    scripts.forEach((s) => s.remove())
    screen.root = root
    all(root, '[data-list]').forEach(prepare)
    connectSearch(root)
    for (const e of all(root, 'header a, nav a')) {
      if (!e.dataset.goto && (e.getAttribute('href') || '#') === '#' && all(e, '.icon').reduce((said, i) => said.replace(text(i), ''), text(e)).trim() === app.dataset.name) e.dataset.goto = 'start'
    }
    badge(root)
    changes.forEach((c) => apply(c, root))
    for (const group of new Set(all(root, '[data-tab], [role=tab]').map((t) => t.closest('[data-tabs], [role=tablist]') || t.parentElement))) {
      const tabs = all(group, '[data-tab], [role=tab]')
      const first = tabs.find((t) => t.getAttribute('aria-selected') === 'true') || tabs[0]
      for (const t of tabs) {
        t.setAttribute('aria-selected', String(t === first))
        const panel = panelOf(root, tabId(t))
        if (panel) panel.hidden = t !== first
      }
    }
    settle(root)
    screen.start = () => {
      screen.start = null
      for (const s of scripts) {
        if (s.src) continue
        try {
          const code = s.textContent.replace(/(?:document|window)\.addEventListener\(\s*['"](?:DOMContentLoaded|load)['"]\s*,/g, 'app.ready(')
          // What a screen's onclick="…" calls has to be findable from outside.
          const named = [...code.matchAll(/^\s*(?:async\s+)?function\s+(\w+)/gm)].map((m) => `if (typeof ${m[1]} === 'function') window.${m[1]} = ${m[1]};`)
          new Function('root', 'app', `${code}\n${named.join('\n')}`)(root, api)
        } catch (error) {
          errors.push(`${screen.name}: ${error.message}`)
        }
      }
    }
    return root
  }

  function show(screen, way) {
    if (now) now.scroll = scroller().scrollTop
    if (playing) play(playing.button)
    document.querySelectorAll('dialog[open]').forEach((d) => d.close())
    const root = mount(screen)
    const swap = () => {
      app.replaceChildren(root)
      now = screen
      if (passed) for (const e of all(root, '[data-show]')) if (e.dataset.show in passed) write(e, passed[e.dataset.show])
      document.title = `${screen.name} · ${app.dataset.name || ''}`.replace(/ · $/, '')
      scroller().scrollTop = way === 'back' ? screen.scroll : 0
      screen.start?.()
      for (const heard of listeners) if (heard.screen && same(heard.screen, screen.name)) heard.then(passed)
    }
    document.documentElement.dataset.way = app.dataset.device === 'phone' ? way : 'fade'
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches
    if (now && document.startViewTransition && !document.hidden && !still) document.startViewTransition(swap)
    else swap()
    if (inFrame) window.parent.postMessage({ openstitch: { type: 'at', screen: screen.name } }, '*')
  }

  const scroller = () => (app.dataset.device === 'phone' && getComputedStyle(app).overflowY === 'auto' ? app : document.scrollingElement)

  function go(name, item) {
    if (same(name, 'back')) return back()
    const screen = screenOf(name)
    if (!screen) return
    passed = item || null
    if (screen === now) return scroller().scrollTo({ top: 0, behavior: 'smooth' })
    if (now) past.push(now)
    show(screen, 'forward')
    if (steps) history.pushState({ at: past.length }, '', `#/${slug(screen.name)}`)
  }

  function back() {
    if (!past.length) return
    if (!steps) show(past.pop(), 'back')
    else history.back()
  }

  // ── Listening ──────────────────────────────────────────────────────────────

  const CONTROL =
    '[data-goto], [data-open], [data-close], [data-toggle], [data-tab], [role=tab], [data-press], [data-add]:not(form), [data-remove], [data-done], [data-step], [data-say], [data-copy], [data-slide], [data-play], [data-seek], [data-peek], [data-fill], [data-sort], [data-pick] button, [data-pick] [role=button], [data-pick] a'

  function act(e) {
    const d = e.dataset
    const group = e.closest('[data-pick]')
    const item = itemOf(e)
    const inside = item?.closest('[data-list]')?.dataset.list
    if (e.matches('[data-tab], [role=tab]')) choose(e)
    if (group && e !== group && e.matches('button, a, [role=button]')) pick(e, group)
    if ('press' in d) press(e)
    if ('play' in d) play(e)
    if ('seek' in d) jump(e)
    if ('peek' in d) peek(e)
    if (d.fill) {
      const field = (e.closest('form, section, main') || now.root).querySelector('input:not([type=hidden]):not([type=checkbox]):not([type=radio])')
      if (field) {
        field.value = d.fill
        field.dispatchEvent(new Event('input', { bubbles: true }))
      }
    }
    if ('step' in d) step(e)
    if ('sort' in d) order(e)
    if (d.add) {
      const from = item || e.closest('[data-item], form, section, article, dialog, main') || now.root
      const fields = fieldsOf(from.querySelector('[data-field], [data-show]') || from.matches('[data-item]') ? from : now.root)
      const chosen = all(from, 'input[type=radio]:checked, [data-pick] [aria-pressed=true]').map(valueOf).filter(Boolean)
      if (chosen.length) fields.detail = chosen.join(', ')
      add(d.add, { qty: '1', ...fields }, true)
    }
    if ('done' in d && item) {
      const done = e.matches('input') ? e.checked : !isDone(item)
      if (inside) alter({ do: 'done', list: inside, key: keyOf(item), done })
      else markDone(item, done)
    }
    if ('remove' in d) {
      if (d.remove) listOf(d.remove).items.slice().forEach((i) => alter({ do: 'remove', list: d.remove, key: i.key }))
      else if (inside) alter({ do: 'remove', list: inside, key: keyOf(item) })
      else (item || e.closest('li, tr, article, [data-floating]'))?.remove()
    }
    if ('slide' in d) {
      const row = (e.closest('section, [data-item], div:has([data-row])') || now.root).querySelector('[data-row]')
      row?.scrollBy({ left: row.clientWidth * 0.8 * (d.slide === 'prev' ? -1 : 1), behavior: 'smooth' })
    }
    if (d.copy) navigator.clipboard?.writeText(d.copy).catch(() => {})
    if (d.toggle) open(d.toggle)
    if ('close' in d) close(e)
    if (d.open) open(d.open)
    if (d.say) say(d.say)
    if ('back' in d && past.length) back()
    else if (d.goto) go(d.goto, item ? fieldsOf(item) : null)
    settle(now.root)
  }

  addEventListener('click', (event) => {
    const target = event.target instanceof Element ? event.target : null
    if (!target) return
    if (target.matches('dialog')) {
      const r = target.getBoundingClientRect()
      if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) target.close()
    }
    const e = target.closest(CONTROL)
    for (const f of all(now.root, '[data-floating]:not([hidden])')) {
      if (!f.contains(target) && e?.dataset.open !== f.id && e?.dataset.toggle !== f.id) f.hidden = true
    }
    const link = target.closest('a')
    if (e && e.matches('input, select')) return
    if (e) {
      const form = e.closest('form')
      if (form && e.matches('.btn[data-goto], button:not([type=button])') && !e.matches('[data-step], [data-press], [data-pick] *, [data-tab], [data-close], [data-remove]')) {
        if (!form.reportValidity()) return event.preventDefault()
        if (form.dataset.add || form.dataset.say || form.dataset.goto) {
          event.preventDefault()
          return send(form, e)
        }
      }
      event.preventDefault()
      return act(e)
    }
    if (link) {
      const href = link.getAttribute('href') || ''
      if (/^(https?:|mailto:|tel:)/.test(href)) return
      event.preventDefault()
      if (href.length > 1 && href[0] === '#') targetOf(decodeURIComponent(href.slice(1)))?.scrollIntoView({ behavior: 'smooth' })
    }
  })

  function send(form, button) {
    const fields = {}
    for (const [name, value] of new FormData(form)) fields[name] = name in fields ? `${fields[name]}, ${value}` : value instanceof File ? value.name : String(value)
    const d = form.dataset
    if (d.add) {
      if (!Object.values(fields).some((v) => v.trim())) return
      add(d.add, fields)
    }
    form.reset()
    if (d.say) say(d.say)
    if (form.closest('dialog') && (d.add || button?.matches('[data-close]'))) form.closest('dialog').close()
    const next = button?.dataset.goto || d.goto
    if (d.open) open(d.open)
    if (next) go(next, fields)
    settle(now.root)
  }

  addEventListener('submit', (event) => {
    event.preventDefault()
    const button = event.submitter
    if (event.target.dataset.add || event.target.dataset.say || event.target.dataset.goto || event.target.dataset.open) send(event.target, button)
    else if (button?.matches(CONTROL)) act(button)
  })
  addEventListener('input', (event) => {
    const e = event.target
    if (e.matches('[data-search]')) sift(now.root, e.dataset.search)
    if (e.matches('input[type=range]')) all(now.root, `[data-shown="${CSS.escape(e.name || e.id)}"]`).forEach((s) => (s.textContent = written(Number(e.value), text(s) || '0')))
  })
  addEventListener('change', (event) => {
    const e = event.target
    const group = e.closest('[data-filters]')
    if (e.matches('[data-done]')) act(e)
    if (group) sift(now.root, group.dataset.filters)
  })
  addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && event.target.matches('input[type=search]:not([data-search])') && !event.target.form) seek(event.target.value)
    if (event.key === 'Escape') {
      const open = all(now.root, '[data-floating]:not([hidden])')
      open.forEach((f) => (f.hidden = true))
      if (inFrame && !open.length && !document.querySelector('dialog[open]')) window.parent.postMessage({ openstitch: { type: 'key', key: 'Escape' } }, '*')
    }
    if ((event.key === 'Enter' || event.key === ' ') && event.target.matches('[role=button], [role=tab]:not(button)')) {
      event.preventDefault()
      event.target.click()
    }
  })
  if (steps) {
    addEventListener('popstate', (event) => {
      const steps = past.length - (event.state?.at ?? 0)
      let to = null
      for (let i = 0; i < steps && past.length; i++) to = past.pop()
      if (to) show(to, 'back')
      else {
        const named = screenOf(location.hash.slice(2))
        if (named && named !== now) {
          past.push(now)
          show(named, 'forward')
        }
      }
    })
  }

  // Cards are carried from one column to another.
  addEventListener('pointerdown', (event) => {
    const box = event.target.closest?.('[data-drag]')
    const card = box && event.button === 0 && event.pointerType !== 'touch' && !event.target.closest('button, a, input') && itemsIn(box).find((i) => i.contains(event.target))
    if (!card) return
    const r = card.getBoundingClientRect()
    const from = { x: event.clientX, y: event.clientY }
    let ghost = null
    const move = (m) => {
      if (!ghost) {
        if (Math.hypot(m.clientX - from.x, m.clientY - from.y) < 6) return
        ghost = card.cloneNode(true)
        ghost.classList.add('is-moving')
        ghost.style.cssText += `position:fixed;z-index:80;width:${r.width}px;left:0;top:0;margin:0;list-style:none`
        app.append(ghost)
        card.classList.add('is-gap')
      }
      const o = app.dataset.device === 'phone' ? app.getBoundingClientRect() : { left: 0, top: 0 }
      ghost.style.transform = `translate(${r.left + m.clientX - from.x - o.left}px, ${r.top + m.clientY - from.y - o.top}px) rotate(1.5deg)`
      const under = document.elementFromPoint(m.clientX, m.clientY)
      const to = under?.closest('[data-drag]') || under?.closest('section, div:has(> [data-drag])')?.querySelector(':scope > [data-drag]')
      if (!to) return
      const next = itemsIn(to).find((i) => i !== card && m.clientY < i.getBoundingClientRect().top + i.offsetHeight / 2)
      to.insertBefore(card, next || null)
    }
    const stop = () => {
      removeEventListener('pointermove', move)
      removeEventListener('pointerup', stop)
      ghost?.remove()
      card.classList.remove('is-gap')
      const to = card.closest('[data-list]')?.dataset.list
      if (box.dataset.list && to && to !== box.dataset.list) {
        record({ do: 'move', list: box.dataset.list, to, key: keyOf(card) })
        keep()
      }
      settle(now.root)
    }
    addEventListener('pointermove', move)
    addEventListener('pointerup', stop)
    event.preventDefault()
  })

  // ── For scripts in screens, and for checking ───────────────────────────────

  addEventListener('error', (event) => errors.push(`${now?.name}: ${event.message}`))
  const api = {
    ready: (then) => then(), go, back, say, open: (id) => open(id), close: () => document.querySelectorAll('dialog[open]').forEach((d) => d.close()),
    add: (list, fields) => add(list, fields),
    remove: (list, key) => alter({ do: 'remove', list, key }),
    set: (list, key, fields) => alter({ do: 'set', list, key, fields }),
    items: (list) => listOf(list).items.map((i) => ({ ...i.fields, done: i.done })),
    onList: (list, then) => listeners.push({ list, then }),
    onShow: (screen, then) => listeners.push({ screen, then }),
    get passed() { return passed },
  }

  /** Why pressing this does nothing, or an empty string when it does something. */
  function dead(e) {
    const d = e.dataset
    const names = screens.map((s) => s.name).join(', ')
    if ('goto' in d && !d.goto) return 'has nowhere to go (data-goto is empty)'
    if (d.goto && !same(d.goto, 'back') && !screenOf(d.goto)) return `goes to “${d.goto}”, which isn't a screen (there are: ${names})`
    for (const id of [d.open, d.toggle]) if (id && !targetOf(id)) return `opens “${id}”, but nothing on this screen has that id`
    if (e.matches('[data-tab], [role=tab]') && !panelOf(now.root, tabId(e)) && !e.closest('[data-pick], [data-filters]')) return `is a tab without a panel (data-panel="${tabId(e)}")`
    if (d.add && !listOf(d.add).shown && !document.querySelector(`[data-count="${CSS.escape(d.add)}"]`)) return `adds to the list “${d.add}”, which no screen shows (data-list="${d.add}")`
    if (e.closest(CONTROL) || e.hasAttribute('onclick')) return ''
    const form = e.closest('form')
    if (form && e.matches('button:not([type=button]), input[type=submit]') && (form.dataset.add || form.dataset.say || form.dataset.goto || form.dataset.open)) return ''
    if (e.matches('summary, input, select, textarea') || e.closest('label, summary')) return ''
    const href = e.getAttribute('href') || ''
    if (/^(https?:|mailto:|tel:)/.test(href) || (href.length > 1 && targetOf(href.slice(1)))) return ''
    return 'does nothing'
  }

  function reset() {
    lists = new Map()
    changes = []
    past = []
    passed = null
    now = null
    if (playing) clearInterval(playing.timer)
    playing = null
    for (const s of screens) s.root = s.start = null
    keep()
    app.replaceChildren()
  }

  window.openstitch = { api, screens: screens.map((s) => s.name), errors, dead, reset, get at() { return now?.name } }

  changes = []
  for (const change of recall()) record(change)
  const opening = screenOf(decodeURIComponent(location.hash.slice(2))) || first()
  if (opening) show(opening, 'forward')
  addEventListener('message', (event) => {
    const order = event.source === window.parent && event.data?.openstitch
    if (order?.type === 'go') go(order.to)
    if (order?.type === 'reset') { reset(); show(screenOf(order.to) || first(), 'forward') }
  })
})()
