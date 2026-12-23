// Goes to every screen and finds what can be pressed but does nothing.
async () => {
  const app = window.openstitch
  const out = []
  const shown = (e) => e.checkVisibility({ checkOpacity: false, checkVisibilityCSS: true }) || e.closest('[data-panel], dialog, [data-floating], details')
  const label = (e) => {
    const copy = e.cloneNode(true)
    copy.querySelectorAll('.icon, svg').forEach((i) => i.remove())
    const words = copy.textContent.replace(/\s+/g, ' ').trim()
    return (e.getAttribute('aria-label') || words || e.querySelector('.icon')?.textContent.trim() || e.getAttribute('title') || e.tagName.toLowerCase()).slice(0, 60)
  }
  const pause = (ms) => new Promise((done) => setTimeout(done, ms))
  // Moving the page and pointing at an empty field are answers too, though nothing on the page changes.
  let answered = false
  for (const move of ['scrollIntoView', 'scrollTo', 'scrollBy', 'focus']) {
    for (const on of [Element.prototype, HTMLElement.prototype, window]) {
      const own = Object.getOwnPropertyDescriptor(on, move)?.value
      if (own) on[move] = function (...how) { answered = true; return own.apply(this, how) }
    }
  }
  document.addEventListener('invalid', () => (answered = true), true)
  for (const name of app.screens) {
    // Said before anything runs, so it's known where the page was if a script there never ends.
    console.debug(`at: ${name}`)
    app.api.go(name)
    await pause(30)
    const root = document.querySelector('#app > .screen')
    const scripted = Boolean([...document.querySelectorAll('template[data-screen]')].find((t) => t.dataset.screen === name)?.content.querySelector('script'))
    const controls = [...root.querySelectorAll('a, button, [role=button], [role=tab]')].filter(shown)
    for (const e of controls) {
      let why = app.dead(e)
      if (!why) continue
      // Greyed out for now, by a script that knows when it makes sense.
      if (scripted && e.disabled) continue
      if (scripted && why === 'does nothing') {
        // Perhaps the screen's own script does something. The only way to know is to press it.
        let changed = false
        const watch = new MutationObserver(() => (changed = true))
        watch.observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true })
        const at = app.at
        answered = false
        e.click()
        await pause(60)
        watch.disconnect()
        if (app.at !== at) app.api.go(name)
        if (changed || answered || app.at !== at) continue
      }
      out.push({ screen: name, label: label(e), why, html: e.outerHTML.slice(0, 300), footer: Boolean(e.closest('footer')) })
    }
  }
  for (const text of app.errors) out.push({ screen: text.split(':')[0], label: 'A script', why: `failed: ${text}`, html: '', footer: false })
  return out
}
