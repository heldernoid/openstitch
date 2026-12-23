// One step of using the app, and what came of it, in words.
async (step) => {
  const app = window.openstitch
  const norm = (s) => String(s || '').replace(/\s+/g, ' ').trim().toLowerCase()
  const words = (e) => {
    const copy = e.cloneNode(true)
    copy.querySelectorAll('.icon, svg').forEach((i) => i.remove())
    return norm(e.getAttribute('aria-label')) || norm(copy.textContent) || norm(e.querySelector('.icon')?.textContent)
  }
  const visible = (e) => e.checkVisibility({ checkVisibilityCSS: true })
  const root = document.querySelector('dialog[open]') || document.querySelector('#app')
  const find = (what, list) => {
    const wanted = norm(what)
    const all = list.filter(visible)
    return all.find((e) => words(e) === wanted) || all.find((e) => words(e).includes(wanted)) || null
  }
  const text = () => {
    const icons = new Set([...document.querySelectorAll('.icon')].map((i) => i.textContent.trim()))
    return document.querySelector('#app').innerText.split(/\s+/).filter((w) => !icons.has(w)).join(' ')
  }
  // What doesn't show in the words: what's ticked, pressed or chosen.
  const state = () => [...root.querySelectorAll('input, select, textarea')].map((e) => `${e.checked}${e.value}`).join() + document.querySelector('#app').innerHTML
  const before = { at: app.at, text: text(), state: state(), toast: document.querySelector('#say p'), dialogs: document.querySelectorAll('dialog[open]').length }
  if (step.go) app.api.go(step.go)
  else if (step.press) {
    const e = find(step.press, [...root.querySelectorAll('a, button, [role=button], [role=tab], summary, label, input[type=checkbox], input[type=radio]')])
    if (!e) return `There's nothing called “${step.press}” to press on ${app.at}.`
    e.click()
  } else if (step.type !== undefined) {
    const fields = [...root.querySelectorAll('input:not([type=checkbox]):not([type=radio]), textarea, select')].filter(visible)
    const said = (e) => norm([e.closest('label')?.textContent, e.id && document.querySelector(`label[for="${CSS.escape(e.id)}"]`)?.textContent, e.placeholder, e.name, e.getAttribute('aria-label')].filter(Boolean).join(' '))
    const e = step.into ? fields.find((f) => said(f).includes(norm(step.into))) : fields[0]
    if (!e) return `There's no field called “${step.into}” on ${app.at}.`
    e.value = step.type
    e.dispatchEvent(new Event('input', { bubbles: true }))
    e.dispatchEvent(new Event('change', { bubbles: true }))
  }
  await new Promise((done) => setTimeout(done, 70))
  const told = []
  if (app.at !== before.at) told.push(`now on ${app.at}`)
  const opened = document.querySelectorAll('dialog[open]').length
  if (opened > before.dialogs) told.push(`a dialog opened: “${document.querySelector('dialog[open]').innerText.replace(/\s+/g, ' ').slice(0, 120)}”`)
  if (opened < before.dialogs) told.push('the dialog closed')
  const toast = document.querySelector('#say p')
  if (toast && toast !== before.toast) told.push(`it said “${toast.textContent}”`)
  const after = text()
  if (app.at === before.at && after !== before.text) {
    const was = new Set(before.text.split(' '))
    const fresh = after.split(' ').filter((w) => !was.has(w)).slice(0, 14).join(' ')
    told.push(fresh ? `new on the screen: “${fresh}”` : 'the screen changed')
  }
  else if (app.at === before.at && !told.length && state() !== before.state) told.push('it shows that it was pressed')
  const what = step.go ? `Went to ${step.go}` : step.press ? `Pressed “${step.press}”` : `Typed “${step.type}”`
  if (step.expect && !norm(document.body.innerText).includes(norm(step.expect))) told.push(`“${step.expect}” isn't there`)
  else if (step.expect) told.push(`“${step.expect}” is there`)
  return `${what}: ${told.join('; ') || 'nothing changed'}.`
}
