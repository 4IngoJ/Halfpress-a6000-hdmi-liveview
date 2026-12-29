const $ = id => document.getElementById(id)
/** Only when it changes: a new text under the mouse makes WebKit drop the click */
const write = (id, text) => { if ($(id).textContent !== String(text)) $(id).textContent = text }
const all = selector => [...document.querySelectorAll(selector)]
const app = window.APP          // set by the Mac app; absent in an ordinary browser
const mode = new URLSearchParams(location.search).get('view') || ''        // '', 'menu' (menu bar) or 'float' (self-view)
const sleep = ms => new Promise(done => setTimeout(done, ms))
const tell = (name, value) => window.webkit.messageHandlers.app.postMessage({ name, value })
const clock = seconds => Math.floor(seconds / 60) + ':' + String(Math.floor(seconds % 60)).padStart(2, '0')
const SHUTTER = 0xd20d, APERTURE = 0x5007, ISO = 0xd21e, EV = 0x5010, RATIO = 0xd211
const NAMES = { [SHUTTER]: 'Shutter', [APERTURE]: 'Aperture', [ISO]: 'ISO', [EV]: 'Exposure compensation' }
let state = {}, mac = null, busy = false

// ---- everything that is set here is kept by the camera program, and every window of the app shows the same
const prefs = { timer: 0, mains: 50, looks: [], view: {}, count: 30, every: 10, styles: [], frame: false, edits: {}, size: 'social', setup: '', intro: '', keys: {}, fine: {}, worked: '' }
const unsaved = new Set()
let luts = [], known = 0, saving
function keep(key) {
  unsaved.add(key); clearTimeout(saving)
  saving = setTimeout(async () => {
    const changes = Object.fromEntries([...unsaved].map(k => [k, prefs[k]]))
    unsaved.clear()
    try { await api('store', changes) } catch (e) { toast(e.message, true) }
  }, 250)
}
async function recall() {
  const store = await api('store')
  for (const key in prefs) if (key in store.saved && !unsaved.has(key)) prefs[key] = store.saved[key]
  const names = store.luts.join('/') + prefs.styles.map(s => s.name).join('/'), changed = recall.names !== names
  luts = store.luts; recall.names = names
  if (document.activeElement !== $('count')) $('count').value = prefs.count
  if (document.activeElement !== $('every')) $('every').value = prefs.every
  showMains(prefs.mains); look(); showKeys()
  if (changed) tiles()
  if (!mode && !wizard.open && !intro.open) firstStart()
}

function segment(id, options, pick) {
  $(id).replaceChildren(...options.map(([value, text]) => Object.assign(document.createElement('button'), { type: 'button', textContent: text, value, onclick: () => pick(value) })))
  return value => { for (const b of $(id).children) b.setAttribute('aria-pressed', b.value === String(value)) }
}

// ---- messages
let toastTimer
function toast(text, error) {
  $('toast').textContent = text; $('toast').classList.toggle('error', !!error); $('toast').hidden = false
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => $('toast').hidden = true, error ? 7000 : 2600)
}

// ---- camera control
async function api(path, body) {
  const r = await fetch('/api/' + path, body && { method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } })
  const data = await r.json()
  if (!r.ok) throw new Error(data.error)
  return data
}
async function act(path, body) {
  busy = true; show()
  try { state = await api(path, body) } catch (e) { toast(e.message, true) }
  busy = false; show()
}
async function refresh() {
  let missed = 0
  for (;;) {
    if (!busy) try {
      const s = await api('state')
      missed = 0
      if (!busy) { state = s; show() }
      if (s.stored !== known) { known = s.stored; await recall() }
    } catch { if (++missed > 3) state = { gone: true, setup: state.setup?.busy && state.setup, message: app ? 'The camera program stopped. Quit the app and open it again.' : 'a6000_remote.py is not running.' }; show() }
    await sleep(document.hidden ? 1500 : 200)
  }
}
const setting = code => state.settings?.find(s => s.code === code)
const choice = s => s?.choices?.find(c => c[0] === s.value)?.[1] || ''

// ---- the dial. Turns count at once and go to the camera one after another; opposite turns cancel out.
const pending = new Map(), goals = new Map()        // goals: where the dial stands until the camera reports the same
let sending = false, selected = null
// Lenses round their f-numbers differently (f/1.7 where another says f/1.8): the lens is right, not the table
function learn(text) {
  const table = TABLES[APERTURE], stop = t => Math.log2(t.slice(2))
  if (/^f\/[\d.]+$/.test(text) && !table.includes(text)) table[table.reduce((best, t, i) => Math.abs(stop(t) - stop(text)) < Math.abs(stop(table[best]) - stop(text)) ? i : best, 0)] = text
}
const place = code => { const text = setting(code)?.text; if (code === APERTURE) learn(text); return TABLES[code].indexOf(text) }
function turn(code, n) {
  if (!n || !state.connected) return
  if (!setting(code)?.enabled) return toast(NAMES[code] + ' cannot be changed in this mode. Turn the mode dial on the camera.', true)
  const table = TABLES[code], from = goals.get(code)?.index ?? Math.max(0, place(code))
  const to = place(code) < 0 ? from + n : Math.max(0, Math.min(table.length - 1, from + n))
  goals.set(code, { index: to, until: Infinity })
  pending.set(code, (pending.get(code) || 0) + to - from)
  show(); send()
}
async function send() {
  if (sending) return
  sending = true
  for (let next; (next = [...pending].find(([, n]) => n));) {
    const [code, n] = next, direction = Math.sign(n)
    pending.set(code, n - direction)
    try { state = await api('step', { code, direction }) } catch (e) { toast(e.message, true); pending.clear(); goals.clear() }
    if (!pending.get(code) && goals.has(code)) goals.get(code).until = Date.now() + 1500
    show()
  }
  sending = false
}
const dial = Dial($('dial'), n => selected && turn(selected, n))
let drawn = null
function pick(code) {
  selected = selected === code ? null : code
  document.body.classList.toggle('dialed', !!selected)
  drawn = null; show()
}
function showDial() {
  for (const [code, goal] of goals) if (goal.until < Date.now() || (goal.until < Infinity && place(code) === goal.index)) goals.delete(code)
  for (const b of $('values').children) {
    const code = +b.dataset.code, s = setting(code), goal = goals.get(code), known = place(code) >= 0
    const text = goal && known ? TABLES[code][goal.index] : s?.text
    const words = !text || text === '-' ? '–' : code === ISO ? 'ISO ' + text : code === EV ? (text === '0' ? '±0' : text) + ' EV' : text
    if (b.textContent !== words) b.textContent = words       // see write()
    b.disabled = !s
    b.classList.toggle('behind', !!pending.get(code))
    b.setAttribute('aria-expanded', selected === code)
    b.setAttribute('aria-label', NAMES[code] + ' ' + b.textContent)
    if (code !== selected) continue
    const safe = code === SHUTTER ? SAFE[prefs.mains] : []
    const now = Math.max(0, place(code))
    dial.set(known ? TABLES[code] : null, now, goal?.index ?? now, safe, drawn !== code)
    drawn = code
    $('dial').setAttribute('aria-label', NAMES[code]); $('dial').setAttribute('aria-valuetext', b.textContent)
    $('dial').setAttribute('aria-valuenow', goal?.index ?? now); $('dial').setAttribute('aria-valuemin', 0); $('dial').setAttribute('aria-valuemax', TABLES[code].length - 1)
    $('dialNote').hidden = code !== SHUTTER && !!s?.enabled
    $('dialNote').firstElementChild.hidden = !s?.enabled
    $('dialNoteText').textContent = s?.enabled ? `No flicker under ${prefs.mains} Hz lights` : 'Set by the camera in this mode'
  }
}
for (const b of $('values').children) b.onclick = () => pick(+b.dataset.code)
// A click anywhere else closes the dial, and still does what it is there for
document.addEventListener('click', e => { if (selected && !e.target.closest('#dock')) pick(selected) }, true)
let scrolled = 0
function scroll(e, code) {
  e.preventDefault()
  scrolled += Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : -e.deltaY
  const steps = Math.trunc(scrolled / 26)
  if (steps) { scrolled -= steps * 26; turn(code, steps) }
}
for (const b of $('values').children) b.addEventListener('wheel', e => scroll(e, +b.dataset.code), { passive: false })
$('dial').addEventListener('wheel', e => scroll(e, selected), { passive: false })

// ---- everything the camera sets directly, on the system's own lists
function fill(list, s) {
  // On Movie the camera only knows these two; the lock is its manual focus
  const choices = s?.code === 0x500a && movie() ? [[0x8004, 'AF-C'], [1, 'AF lock']] : s?.choices || [], wanted = JSON.stringify(choices)
  if (list.dataset.choices !== wanted) { list.replaceChildren(...choices.map(([v, t]) => new Option(list.title === 'White balance' && t === 'Auto' ? 'Auto WB' : t, v))); list.dataset.choices = wanted }
  if (s && document.activeElement !== list) list.value = s.value
  list.disabled = busy || !s?.enabled
}
function change(list) { const value = +list.value; list.blur(); act('set', { code: +list.dataset.setting, value }) }
function showSettings() {
  const settings = state.connected ? state.settings.filter(s => s.choices) : []
  $('noSettings').hidden = settings.length > 0
  const rows = $('settingRows')
  if (rows.dataset.codes !== settings.map(s => s.code).join()) {
    rows.dataset.codes = settings.map(s => s.code).join()
    rows.replaceChildren(...settings.map(s => {
      const row = Object.assign(document.createElement('div'), { className: 'line' }), id = 'all' + s.code
      const list = Object.assign(document.createElement('select'), { id })
      list.dataset.setting = s.code
      row.append(Object.assign(document.createElement('label'), { textContent: s.label, htmlFor: id }), list)
      return row
    }))
    for (const list of rows.querySelectorAll('select')) list.onchange = () => change(list)
  }
  for (const list of all('[data-setting]')) fill(list, setting(+list.dataset.setting))
}
for (const list of $('more').querySelectorAll('select')) list.onchange = () => change(list)

// ---- looks: every setting under one name
const current = () => Object.fromEntries((state.settings || []).filter(s => s.enabled).map(s => [s.code, s.choices ? s.value : s.text]))
const matches = look => Object.entries(look.settings).every(([code, value]) => { const s = setting(+code); return !s?.enabled || (s.choices ? s.value : s.text) === value })
let applying = false
async function wear(look) {
  if (applying || !state.connected) return
  applying = true; toast('Setting ' + look.name + ' ...')
  try { state = await api('wear', { name: look.name }); toast(look.name + ' is set') } catch (e) { toast(e.message, true) }
  applying = false; show()
}
function showLooks() {
  const key = JSON.stringify(prefs.looks) + state.connected + prefs.looks.map(matches)
  if ($('lookList').dataset.key === key) return
  $('lookList').dataset.key = key
  $('noLooks').hidden = prefs.looks.length > 0
  $('lookList').replaceChildren(...prefs.looks.map((look, i) => {
    const row = Object.assign(document.createElement('div'), { className: 'look' }), use = document.createElement('button'), drop = document.createElement('button')
    const s = look.settings
    use.append(Object.assign(document.createElement('b'), { textContent: look.name }),
      Object.assign(document.createElement('small'), { textContent: matches(look) && state.connected ? 'In use' : [s[SHUTTER], s[APERTURE], s[ISO] && 'ISO ' + s[ISO]].filter(Boolean).join('   ') }))
    use.disabled = !state.connected
    use.onclick = () => { $('looks').hidePopover(); wear(look) }
    drop.className = 'icon'; drop.setAttribute('aria-label', 'Delete ' + look.name); drop.title = 'Delete'
    drop.innerHTML = '<svg><use href="#i-close"/></svg>'
    drop.onclick = () => { prefs.looks.splice(i, 1); keep('looks'); showLooks() }
    row.append(use, drop)
    return row
  }))
}
$('saveLook').onsubmit = e => {
  e.preventDefault()
  if (!state.connected) return toast('Connect the camera by USB to save its settings.', true)
  const name = $('lookName').value.trim()
  if (!name) return
  prefs.looks = [...prefs.looks.filter(l => l.name !== name), { name, settings: current() }]
  $('lookName').value = ''; keep('looks'); showLooks()
}

// ---- photo, focus, recording, countdown, interval
let counting = 0
async function countdown(then) {
  if (counting) { counting = 0; $('countdown').hidden = true; return }          // pressing again cancels
  const mine = counting = Date.now()
  for (let left = prefs.timer; left > 0; left--) {
    $('countdown').textContent = left; $('countdown').hidden = false
    await sleep(1000)
    if (counting !== mine) return
  }
  counting = 0; $('countdown').hidden = true
  then()
}
const recording = () => !!(mac?.recording || state.recording)
$('shutter').onclick = () => countdown(() => act('shutter', {}))
$('record').onclick = () => {
  const start = () => app ? tell('record') : act('movie', { on: !state.recording })
  recording() ? start() : countdown(start)
}
let focusing = false
const focus = on => { if (focusing !== on && (state.connected || !on)) { focusing = on; return act('focus', { on }) } }
// On Movie, AF locks the focus where it is found, and a second click lets the camera follow again
const movie = () => /^Movie/.test(state.mode || ''), locked = () => movie() && setting(0x500a)?.value === 1
let pressed, down = false
const press = () => { if (!down) { down = true; pressed = locked() ? null : focus(true) } }
async function letGo() {
  if (!down) return
  down = false
  if (!movie()) return focus(false)
  await pressed               // or the press could reach the camera last and stay
  focusing = false
  const before = locked()
  await act('lock', {})
  if (locked()) { fine('focus', 'MF Movie'); toast('Focus is locked. Click again for AF-C.') } else if (before) toast('AF-C follows you again')
}
const cancel = () => { down = false; focus(false) }
$('focus').onpointerdown = e => { $('focus').setPointerCapture(e.pointerId); press() }
$('focus').onpointerup = letGo
$('focus').onpointercancel = $('focus').onblur = cancel
$('focus').onkeydown = e => { if (['Space', 'Enter'].includes(e.code) && !e.repeat) { e.preventDefault(); press() } }
$('focus').onkeyup = letGo
const showTimer = segment('timer', [[0, 'Off'], [3, '3 s'], [10, '10 s']], v => { prefs.timer = v; keep('timer'); show() })
for (const id of ['count', 'every']) $(id).onchange = () => { if ($(id).validity.valid) { prefs[id] = +$(id).value; keep(id) } }
$('interval').onsubmit = e => {
  e.preventDefault()
  act('interval', state.interval?.left ? { count: 0, every: 10 } : { count: +$('count').value, every: +$('every').value })
}

// ---- what is going on
let recordingSince = 0, lastFile, lastMessage = '', dismissed = false, picture = false
function show() {
  const on = !!state.connected, message = state.message || ''
  $('status').className = 'glass' + (on ? ' on' : '')
  write('statusText', on ? (state.mode ? 'A6000, mode ' + state.mode : 'A6000') : state.gone ? 'Program stopped' : 'Camera not connected')
  $('battery').hidden = !on || !(state.battery >= 0); write('battery', state.battery + ' %')
  $('battery').className = state.battery <= 15 ? 'low' : ''
  document.body.classList.toggle('offline', !on)
  if (message !== lastMessage && message && !/^(Looking for|No camera found|Connection lost|The camera is in the wrong)/.test(message)) toast(message, true)
  lastMessage = message
  showDial(); showSettings(); showLooks(); showGuide(message); showSetup(); showFeedback()
  if (page === 'home') showHome()

  $('brackets').className = [2, 6].includes(state.focus) ? 'locked' : [3, 7].includes(state.focus) ? 'failed' : ''
  $('focus').className = locked() ? 'locked' : $('brackets').className; $('focus').disabled = !on
  if ($('focus').textContent !== (locked() ? 'AFL' : 'AF')) $('focus').textContent = locked() ? 'AFL' : 'AF'
  $('focus').setAttribute('aria-pressed', locked())
  $('shutter').disabled = !on || busy || !!state.recording
  $('record').disabled = !recording() && (app ? mac?.recordTo === 'camera' ? !on : !picture : !on || busy)
  $('record').className = recording() ? 'recording' : ''
  $('record').setAttribute('aria-label', recording() ? 'Stop recording' : 'Record')
  recordingSince = mac?.recording || (state.recording ? recordingSince || Date.now() : 0)
  const left = state.interval?.left
  $('recPill').hidden = !recording() && !left
  $('recPill').firstElementChild.hidden = !recording()
  write('recTime', recording() ? clock((Date.now() - recordingSince) / 1000) : left ? `${left} photos left, next in ${state.interval.next} s` : '')
  $('level').hidden = !mac?.recording || !mac?.microphone
  write('intervalStart', left ? 'Stop' : 'Start'); $('intervalStart').disabled = !on
  const photos = $('count').value * 1, length = (photos - 1) * $('every').value
  write('intervalText', left ? left + ' photos left' : photos > 0 ? 'Takes ' + (length < 60 ? length + ' s' : Math.round(length / 60) + ' min') : '')
  showTimer(prefs.timer)
  all('[popovertarget=capture]')[0].classList.toggle('set', prefs.timer > 0 || !!left)

  const file = state.files?.[0]
  if (lastFile !== undefined && file && file !== lastFile) { toast('Saved ' + file); if (page === 'library' || page === 'home') library() }
  if (on || file) lastFile = file || null
  write('setCamera', on ? 'Connected by USB' : 'Not connected')
  write('folder', state.folder || ''); $('folder').title = state.folder || ''
}

// ---- the guide, shown while no camera is found
function showGuide(message) {
  const wrongMode = message.startsWith('The camera is in the wrong USB mode')
  const missing = !state.connected && (wrongMode || /^(No camera found|Connection lost|Looking for)/.test(message))
  if (state.connected && !guideAsked) dismissed = false
  const open = !mode && ((missing && !dismissed) || guideAsked)
  $('guide').hidden = !open
  document.body.classList.toggle('guiding', open)
  $('stepHdmi').className = picture ? 'done' : ''
  $('stepUsb').className = state.connected || wrongMode ? 'done' : ''
  $('stepMode').className = state.connected ? 'done' : wrongMode ? 'now' : ''
  $('stepMenu').className = state.connected && picture ? 'done' : ''
}
let guideAsked = false
$('hideGuide').onclick = () => { dismissed = true; guideAsked = false; show() }
$('showGuide').onclick = () => { guideAsked = true; go('live'); show() }
$('status').onclick = () => { if (state.connected) go('settings'); else { dismissed = guideAsked = false; go('live'); show() } }

// ---- sections
let page = 'home'
function go(to) {
  page = to; document.body.dataset.view = to
  for (const m of all('[data-page]')) m.hidden = m.dataset.page !== to
  for (const b of all('#nav button')) b.dataset.go === (to === 'editor' ? 'library' : to) ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current')
  document.body.classList.remove('clean')
  if (to === 'library' || to === 'home') library()
  if (to === 'prompter') drawProgress()
  if (to === 'editor') draw()
  show()
}
for (const b of all('[data-go]')) b.onclick = () => go(b.dataset.go)
$('homeGuide').onclick = () => $('showGuide').click()

// ---- home: is everything ready, and what was last
let light           // how bright the middle of the picture is
setInterval(() => { if (page === 'home' && !document.hidden) light = picture && $('homeFrame').width > 300 ? brightness($('homeFrame')) : undefined }, 1000)
const fine = (id, value) => { prefs.fine = { ...prefs.fine, [id]: value }; keep('fine'); show() }
const FIXES = {
  light: () => { go('live'); if (selected !== APERTURE) pick(APERTURE) },
  shutter: () => { go('live'); if (selected !== SHUTTER) pick(SHUTTER) },
  slow: () => { go('live'); if (selected !== ISO) pick(ISO) },
  focus: () => go('live'),
  bars: () => act('set', { code: RATIO, value: 2 }),
}
function showChecks(list) {
  const key = JSON.stringify(list)
  if ($('homeChecks').dataset.key === key) return
  $('homeChecks').dataset.key = key; $('homeChecks').hidden = !list.length
  $('homeChecks').replaceChildren(...list.map(({ id, title, text, go, value, ok }) => {
    const row = document.createElement('li'), words = document.createElement('span')
    words.append(Object.assign(document.createElement('b'), { textContent: title }), Object.assign(document.createElement('small'), { textContent: text }))
    row.append(words)
    const done = () => { prefs.worked = 'done'; keep('worked'); show() }
    if (id === 'worked') row.append(Object.assign(document.createElement('a'), { textContent: go, target: '_blank', rel: 'noopener', onclick: () => setTimeout(done),
      href: issue('worked', 'The change worked: my A6000 starts with the live picture.', facts()) }))
    else if (go) row.append(Object.assign(document.createElement('button'), { textContent: go, onclick: FIXES[id] }))
    if (ok) row.append(Object.assign(document.createElement('button'), { textContent: ok, onclick: () => fine(id, value) }))
    else if (value || id === 'worked') {
      const hide = Object.assign(document.createElement('button'), { className: 'icon', title: 'Hide', innerHTML: '<svg><use href="#i-close"/></svg>', onclick: () => id === 'worked' ? done() : fine(id, value) })
      hide.setAttribute('aria-label', 'Hide: ' + title); row.append(hide)
    }
    return row
  }))
}
function showHome() {
  const on = !!state.connected, size = mac?.picture?.width ? `${mac.picture.width} × ${mac.picture.height}` + (mac.picture.fps ? ` at ${mac.picture.fps} fps` : '') : ''
  const list = on && picture ? checks({ battery: state.battery, shutter: setting(SHUTTER)?.text, auto: !setting(SHUTTER)?.enabled, focusMode: setting(0x500a)?.value, ratio: setting(RATIO)?.enabled ? setting(RATIO).value : 0, light, mains: prefs.mains, worked: prefs.worked, mode: state.mode }, prefs.fine) : []
  const due = list.filter(c => c.id !== 'worked').length
  showChecks(list)
  const [title, text] = state.gone ? ['The camera program stopped', state.message]
    : on && picture ? [!due ? 'Ready for your call' : due === 1 ? 'One thing to check before your call' : `${due} things to check before your call`, [state.mode && `Mode ${state.mode}.`, state.battery >= 0 && `Battery ${state.battery} %.`, size && `The picture comes in at ${size}.`].filter(Boolean).join(' ')]
    : on ? ['The picture is missing', 'The camera is connected by USB. Check the HDMI cable, and that the right capture card is chosen under Settings.']
    : picture ? ['The controls are missing', 'The live picture is there. Connect USB as well to set the camera and take photos from here.']
    : ['Connect your A6000', 'HDMI brings the picture. USB brings the controls and your photos.']
  write('homeTitle', title); write('homeText', text || '')
  $('homeLive').hidden = !picture; $('homeGuide').hidden = (on && picture) || !!state.gone; $('homeGuide').classList.toggle('white', !picture)
  $('homeFrame').hidden = !picture; $('homeRig').hidden = picture
  const script = $('script').value.trim(), minutes = script.split(/\s+/).length / (mac?.script.speed || 140)
  write('homeScript', script.replace(/\s+/g, ' ') || 'Write what you want to say and read it while you look into the lens.')
  write('homeTime', !script ? '' : minutes < 1 ? 'Less than a minute' : `About ${Math.round(minutes)} min at your speed`)
}
// Panels sit above the button that opens them
for (const panel of all('.panel')) panel.addEventListener('toggle', e => {
  if (e.newState !== 'open') return
  const button = all(`[popovertarget=${panel.id}]`)[0].getBoundingClientRect(), dock = $('dock').getBoundingClientRect()
  panel.style.left = Math.max(12, Math.min(innerWidth - panel.offsetWidth - 12, button.x + button.width / 2 - panel.offsetWidth / 2)) + 'px'
  panel.style.bottom = innerHeight - (mode ? button.top : dock.top) + 10 + 'px'
})

// ---- library
let files = [], open = 0
const isMovie = name => /\.(mov|mp4)$/i.test(name)
async function library() {
  let list
  try { list = await api('library') } catch (e) { return toast(e.message, true) }
  const groups = new Map()
  for (const f of list) {           // RAW and JPEG of one shot are one tile
    const stem = f.name.replace(/\.[^.]+$/, ''), g = groups.get(stem)
    if (g && !isMovie(f.name)) { g.names.push(f.name); g.size += f.size; if (/\.jpg$/i.test(f.name)) g.name = f.name } else groups.set(isMovie(f.name) ? f.name : stem, { ...f, names: [f.name] })
  }
  files = [...groups.values()]
  $('homeShots').replaceChildren(...files.slice(0, 4).map(fileTile)); $('homeEmpty').hidden = files.length > 0
  $('noFiles').hidden = files.length > 0
  const key = JSON.stringify(files)
  if ($('shelf').dataset.key === key) return
  $('shelf').dataset.key = key; $('shelf').replaceChildren()
  let day, grid
  files.forEach((f, i) => {
    const date = new Date(f.time * 1000), name = date.toDateString() === new Date().toDateString() ? 'Today' : date.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
    if (name !== day) { day = name; grid = Object.assign(document.createElement('div'), { className: 'day' }); $('shelf').append(Object.assign(document.createElement('h2'), { textContent: name }), grid) }
    grid.append(fileTile(f, i))
  })
}
function fileTile(f, i) {
  const tile = Object.assign(document.createElement('button'), { onclick: () => view(i) }), url = encodeURIComponent(f.name)
  tile.setAttribute('aria-label', (isMovie(f.name) ? 'Movie ' : 'Photo ') + f.name)
  tile.append(isMovie(f.name) ? Object.assign(document.createElement('video'), { src: `/media/${url}#t=0.1`, preload: 'metadata', muted: true })
    : Object.assign(document.createElement('img'), { src: '/preview/' + url, loading: 'lazy', alt: '' }))
  const kind = isMovie(f.name) ? 'Movie' : f.names.length > 1 ? 'RAW + JPEG' : /\.arw$/i.test(f.name) ? 'RAW' : ''
  if (kind) tile.append(Object.assign(document.createElement('span'), { textContent: kind }))
  return tile
}
function view(i) {
  open = Math.max(0, Math.min(files.length - 1, i))
  const f = files[open]
  if (!f) return $('viewer').close()
  const url = encodeURIComponent(f.name)
  const item = isMovie(f.name) ? Object.assign(document.createElement('video'), { src: '/media/' + url, controls: true, autoplay: true })
    : Object.assign(document.createElement('img'), { src: `/preview/${url}?large`, alt: f.name })
  item.onerror = () => $('stage').replaceChildren(Object.assign(document.createElement('p'), { className: 'soft', textContent: 'This file cannot be shown here.' }))
  $('stage').replaceChildren(item)
  $('viewerName').textContent = f.name
  $('viewerInfo').textContent = new Date(f.time * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }) + '   ' + (f.size / 1e6).toFixed(f.size < 1e7 ? 1 : 0) + ' MB'
  $('older').hidden = open >= files.length - 1; $('newer').hidden = open <= 0
  $('editPhoto').hidden = isMovie(f.name)
  if (!$('viewer').open) $('viewer').showModal()
}
$('older').onclick = () => view(open + 1)
$('newer').onclick = () => view(open - 1)
$('editPhoto').onclick = () => openEditor(files[open])
$('closeViewer').onclick = () => $('viewer').close()
$('viewer').onclose = () => $('stage').replaceChildren()
$('viewer').onkeydown = e => { if (e.target.tagName !== 'VIDEO' && ['ArrowLeft', 'ArrowRight'].includes(e.code)) { e.preventDefault(); const to = open + (e.code === 'ArrowRight' ? 1 : -1); if (files[to]) view(to) } }
$('reveal').onclick = () => act('reveal', { name: files[open].name })
$('trash').onclick = async () => {
  const f = files[open]
  for (const name of f.names) tell('trash', name)
  await sleep(500); await library(); view(open)
  if (!files.some(x => x.name === f.name)) toast('Moved to the Trash')
}

// ---- view tools
const CROPS = [['', 0], ['16:9', 16 / 9], ['9:16', 9 / 16], ['1:1', 1], ['4:5', 4 / 5], ['2.35', 2.35]]
let zoom = 1, pan = [50, 50]
function look() {
  for (const b of all('[data-tool]')) b.setAttribute('aria-pressed', !!prefs.view[b.dataset.tool])
  const crop = CROPS[prefs.view.crop || 0][0]
  $('crop').setAttribute('aria-pressed', !!crop); $('crop').classList.toggle('worded', !!crop); $('cropText').textContent = crop
  $('zoom').setAttribute('aria-pressed', zoom > 1); $('zoom').classList.toggle('worded', zoom > 1); $('zoomText').textContent = zoom > 1 ? zoom + '×' : ''
  $('view').style.transform = `scale(${zoom * (prefs.view.mirror ? -1 : 1)}, ${zoom})`
  $('view').style.transformOrigin = `${prefs.view.mirror && zoom > 1 ? 100 - pan[0] : pan[0]}% ${pan[1]}%`
  $('live').classList.toggle('zoomed', zoom > 1)
  $('histogram').hidden = !prefs.view.histogram
  marks()
}
const toggle = name => { prefs.view[name] = !prefs.view[name]; keep('view'); look() }
const magnify = step => { zoom = [1, 2, 4][([1, 2, 4].indexOf(zoom) + step + 3) % 3]; if (zoom === 1) pan = [50, 50]; look() }
const crop = () => { prefs.view.crop = ((prefs.view.crop || 0) + 1) % CROPS.length; keep('view'); look() }
const clean = () => { document.body.classList.toggle('clean'); if (document.body.classList.contains('clean')) toast('Press ' + keyFor('clean') + ' or click to bring the controls back') }
for (const b of all('[data-tool]')) b.onclick = () => toggle(b.dataset.tool)
$('zoom').onclick = () => magnify(1)
$('crop').onclick = crop
$('clean').onclick = e => { e.stopPropagation(); clean() }
$('live').addEventListener('click', e => { if (document.body.classList.contains('clean')) { clean(); e.stopPropagation() } }, true)
let dragged = null
$('view').onpointerdown = e => {
  if (mode === 'float') return tell('drag')
  if (zoom > 1) { $('view').setPointerCapture(e.pointerId); dragged = [e.clientX, e.clientY] }
}
$('view').onpointermove = e => {
  if (!dragged) return
  const box = $('live').getBoundingClientRect(), by = [(e.clientX - dragged[0]) / box.width, (e.clientY - dragged[1]) / box.height]
  pan = pan.map((p, i) => Math.max(0, Math.min(100, p - by[i] * 100 / (zoom - 1))))
  dragged = [e.clientX, e.clientY]; look()
}
$('view').onpointerup = $('view').onpointercancel = () => dragged = null

// Peaking, zebra and histogram are worked out from a small copy of the picture
const small = document.createElement('canvas'), reader = small.getContext('2d', { willReadFrequently: true })
function marks() {
  const source = app ? $('frame') : $('video'), width = source.videoWidth || source.width, height = source.videoHeight || source.height
  const layer = $('marks'), paint = layer.getContext('2d'), there = !!width && !source.hidden && picture
  const w = 640, h = there ? Math.round(w * height / width) : 360
  if (layer.width !== w || layer.height !== h) Object.assign(layer, { width: w, height: h })
  paint.clearRect(0, 0, w, h)
  if (there && (prefs.view.peaking || prefs.view.zebra || prefs.view.histogram)) {
    if (small.width !== w || small.height !== h) Object.assign(small, { width: w, height: h })
    reader.drawImage(source, 0, 0, w, h)
    const data = reader.getImageData(0, 0, w, h).data, light = new Uint8Array(w * h), bins = new Uint32Array(64)
    for (let i = 0; i < w * h; i++) { light[i] = (data[i * 4] * 54 + data[i * 4 + 1] * 183 + data[i * 4 + 2] * 19) >> 8; bins[light[i] >> 2]++ }
    if (prefs.view.peaking || prefs.view.zebra) {
      const out = paint.createImageData(w, h), colour = out.data, phase = Date.now() / 100 | 0
      for (let y = 0; y < h - 1; y++) for (let x = 0; x < w - 1; x++) {
        const i = y * w + x
        if (prefs.view.peaking && Math.abs(light[i + 1] - light[i]) + Math.abs(light[i + w] - light[i]) > 42) colour.set([157, 184, 255, 255], i * 4)
        else if (prefs.view.zebra && light[i] > 235) colour.set((x + y + phase) % 10 < 5 ? [0, 0, 0, 200] : [255, 255, 255, 200], i * 4)
      }
      paint.putImageData(out, 0, 0)
    }
    if (prefs.view.histogram) {
      const graph = $('histogram').getContext('2d'), top = Math.max(...bins.slice(1, 63), 1)
      graph.clearRect(0, 0, 192, 72)
      bins.forEach((n, i) => { const tall = Math.min(1, n / top) * 70; graph.fillStyle = i > 61 && n > w * h * 0.01 ? '#ffb454' : '#fff'; graph.fillRect(i * 3, 72 - tall, 1.6, tall) })
    }
  }
  const ratio = CROPS[prefs.view.crop || 0][1]
  if (ratio) {
    const cw = Math.min(w, h * ratio), ch = Math.min(h, w / ratio), x = (w - cw) / 2, y = (h - ch) / 2
    paint.fillStyle = '#000000a6'
    paint.beginPath(); paint.rect(0, 0, w, h); paint.rect(x, y, cw, ch); paint.fill('evenodd')
  }
  if (prefs.view.grid) {
    paint.strokeStyle = '#ffffff73'; paint.lineWidth = 0.8; paint.beginPath()
    for (const t of [1 / 3, 2 / 3]) { paint.moveTo(w * t, 0); paint.lineTo(w * t, h); paint.moveTo(0, h * t); paint.lineTo(w, h * t) }
    paint.stroke()
  }
}
setInterval(() => { if (!document.hidden && page === 'live' && (prefs.view.peaking || prefs.view.zebra || prefs.view.histogram)) marks() }, 100)

// ---- light bars: microphone level and script progress
const levels = Array(9).fill(0)
function level(value) {
  levels.push(value); levels.shift()
  const c = $('level'), paint = c.getContext('2d')
  paint.clearRect(0, 0, 88, 32); paint.fillStyle = '#fff'
  levels.forEach((v, i) => { const tall = 5 + v / 100 * 27; paint.beginPath(); paint.roundRect(i * 10 + 1, 16 - tall / 2, 4, tall, 2); paint.fill() })
}

// ---- prompter
const position = () => mac ? Math.min(1, mac.script.position + (mac.script.playing ? Math.max(0, Date.now() - mac.script.since) / 1000 * mac.script.pace : 0)) : 0
function drawProgress() {
  const c = $('progress'), ratio = devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight
  if (!w || !mac) return
  if (c.width !== Math.round(w * ratio)) Object.assign(c, { width: Math.round(w * ratio), height: Math.round(h * ratio) })
  const paint = c.getContext('2d'), at = position(), count = Math.floor(w / 9)
  paint.setTransform(ratio, 0, 0, ratio, 0, 0); paint.clearRect(0, 0, w, h)
  for (let i = 0; i < count; i++) {
    const x = i * w / count + 2, off = i / count - at, near = Math.exp(-((off * count / 3.2) ** 2)), tall = 8 + near * 28
    paint.globalAlpha = off < 0 ? 0.9 : 0.26 + near * 0.74; paint.fillStyle = '#fff'
    paint.shadowColor = '#9db8ff'; paint.shadowBlur = near > 0.5 ? 10 * ratio : 0
    paint.beginPath(); paint.roundRect(x, h / 2 - tall / 2, 2, tall, 1); paint.fill()
  }
  paint.shadowBlur = 0
  const left = mac.script.pace ? (1 - at) / mac.script.pace : 0
  $('remaining').textContent = left ? clock(left) : '0:00'
  c.setAttribute('aria-valuenow', Math.round(at * 100)); c.setAttribute('aria-valuetext', clock(left) + ' left')
  if (mac.script.playing) { const s = $('script'); s.scrollTop = at * (s.scrollHeight - s.clientHeight) }
}
function animate() {
  if (page === 'prompter' && mac?.script.playing) drawProgress()
  requestAnimationFrame(animate)
}
const seek = e => { const r = $('progress').getBoundingClientRect(); tell('seek', Math.max(0, Math.min(1, (e.clientX - r.x) / r.width))) }
$('progress').onpointerdown = e => { $('progress').setPointerCapture(e.pointerId); seek(e) }
$('progress').onpointermove = e => { if (e.buttons) seek(e) }
$('progress').onkeydown = e => { const by = { ArrowLeft: -0.02, ArrowRight: 0.02 }[e.code]; if (by) { e.preventDefault(); tell('seek', Math.max(0, Math.min(1, position() + by))) } }
let typing
$('script').oninput = () => { clearTimeout(typing); typing = setTimeout(() => tell('script', $('script').value), 250) }
const showShow = segment('show', [['picture', 'Camera'], ['script', 'Script'], ['both', 'Both']], v => tell('show', v))
const play = () => {
  if (!$('script').value.trim()) { go('prompter'); $('script').focus(); return toast('Write a script first.') }
  if (!mac.script.playing && mac.script.show === 'picture') tell('show', 'both')
  tell('play')
}

// ---- what the Mac app says
const showRecordTo = segment('recordTo', [['mac', 'This Mac'], ['camera', 'Memory card']], v => tell('recordTo', v))
const showMains = segment('mains', [[50, '50 Hz'], [60, '60 Hz']], v => { prefs.mains = v; keep('mains'); showMains(v); drawn = null; show() })
showMains(prefs.mains)
const options = (list, devices, chosen, first = []) => {
  const wanted = JSON.stringify([first, devices])
  if (list.dataset.options !== wanted) { list.dataset.options = wanted; list.replaceChildren(...first.map(([v, t]) => new Option(t, v)), ...devices.map(d => new Option(d.name, d.id))) }
  if (document.activeElement !== list) list.value = chosen
}
let problem = ''
window.appState = s => {
  const first = !mac
  mac = s
  const { tablet, script } = s
  for (const id of ['tablet', 'quickTablet']) $(id).setAttribute('aria-checked', tablet.on)
  $('displayWindow').setAttribute('aria-checked', tablet.window)
  write('tabletStatus', tablet.status + (tablet.lag ? `, ${tablet.lag} ms delay` : ''))
  $('mirrorH').setAttribute('aria-pressed', tablet.mirrorH); $('mirrorV').setAttribute('aria-pressed', tablet.mirrorV)
  write('rotate', `Turn ${tablet.turns * 90}°`)
  showShow(script.show); showRecordTo(s.recordTo)
  if (document.activeElement !== $('speed')) $('speed').value = script.speed
  if (document.activeElement !== $('size')) $('size').value = script.size
  write('speedText', Math.round(script.speed) + ' words a minute'); write('sizeText', script.size + ' %')
  $('playIcon').setAttribute('href', script.playing ? '#i-pause' : '#i-play'); $('play').setAttribute('aria-label', script.playing ? 'Pause the script' : 'Start the script')
  write('quickPlayText', script.playing ? 'Pause the script' : 'Start the script')
  for (const id of ['selfView', 'quickSelf']) $(id).setAttribute(id === 'selfView' ? 'aria-pressed' : 'aria-checked', s.selfView)
  $('login').setAttribute('aria-checked', s.login)
  $('updateRow').hidden = $('checkUpdates').hidden = s.updates == null; $('updates').setAttribute('aria-checked', !!s.updates)
  options($('card'), s.cards, s.picture.id, s.picture.id ? [] : [['', s.cards.length ? 'Choose' : 'None found']])
  options($('microphone'), s.microphones, s.microphone, [['', 'No sound']])
  write('cardInfo', s.picture.width ? `${s.picture.width} × ${s.picture.height}, ${s.picture.fps} fps` : '')
  write('cardName', s.picture.name ? '“' + s.picture.name + '”' : 'the capture card')
  if (s.problem && s.problem !== problem) toast(s.problem, true)
  problem = s.problem; showKeys()
  if (first) fetch(`http://127.0.0.1:${app.frames}/prompter?after=0`).then(r => r.json()).then(p => { $('script').value = p.text }).catch(() => {})
  drawProgress(); show()
}

// ---- keyboard
const ARROWS = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 }
document.onkeydown = e => {
  if (e.metaKey || e.ctrlKey || e.altKey || page !== 'live' || wizard.open || intro.open || /^(SELECT|TEXTAREA|INPUT)$/.test(e.target.tagName) || $('viewer').open) return
  if (e.key === '+' || e.key === '-') return magnify(e.key === '+' ? 1 : -1)
  if (e.key === 'Escape') { e.preventDefault(); if (selected) pick(selected); document.body.classList.remove('clean'); zoom = 1; pan = [50, 50]; return look() }
  if (ARROWS[e.key]) { e.preventDefault(); return selected && turn(selected, ARROWS[e.key]) }
  const key = keyOf(e), id = Object.keys(ACTIONS).find(id => keyFor(id) === key)
  if (!id || (key === 'Space' && e.target.tagName === 'BUTTON')) return         // the space bar presses the button that has the focus
  e.preventDefault()
  if (id === 'focus') return e.repeat || press()
  if (id !== 'photo' || !e.repeat) ACTIONS[id][2]()
}
document.onkeyup = e => { if (keyOf(e) === keyFor('focus')) letGo() }
window.onblur = cancel      // the key may be let go in another window

// ---- the picture
const hint = text => { $('hint').textContent = text }
const seen = there => { if (picture !== there) { picture = there; show(); marks() } }
// Decoded first and then drawn in one go. Swapping an <img> source showed black in between.
async function paint(canvas, blob) {
  const image = await createImageBitmap(blob)
  if (canvas.width !== image.width || canvas.height !== image.height) Object.assign(canvas, { width: image.width, height: image.height })
  canvas.getContext('2d').drawImage(image, 0, 0)
  image.close()
}
async function frames() {
  $('video').hidden = true
  for (let after = 0; ;) {
    const frame = $(page === 'home' ? 'homeFrame' : 'frame')
    if (document.hidden || !['live', 'home'].includes(page)) { await sleep(200); continue }
    try {
      const r = await fetch(`http://127.0.0.1:${app.frames}/frame/mac?after=${after}`)
      if (r.status === 200) {
        after = +r.headers.get('X-Seq')
        await paint(frame, await r.blob())
        if (mac?.recording) level(+r.headers.get('X-Level'))
        frame.hidden = false; hint(''); seen(true)
      } else { frame.hidden = true; seen(false); hint(await r.text()); await sleep(700) }
    } catch { frame.hidden = true; seen(false); hint('No picture from the app.'); await sleep(1000) }
  }
}
// In a browser the capture card is an ordinary camera
let stream
const devices = async () => (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'videoinput')
async function preview() {
  try {
    let list = await devices()
    if (list.length && !list[0].label) {          // names are only visible after the user agreed
      (await navigator.mediaDevices.getUserMedia({ video: true })).getTracks().forEach(t => t.stop())
      list = await devices()
    }
    const chosen = list.find(d => d.deviceId === localStorage.source) || list.find(d => /hdmi|capture|cam link|usb.?video|usb3/i.test(d.label))
    $('card').replaceChildren(new Option('Choose', ''), ...list.map(d => new Option(d.label, d.deviceId)))
    if (!chosen) return hint('No capture card found. Connect it, or choose it under Settings.')
    $('card').value = chosen.deviceId; $('cardName').textContent = '“' + chosen.label + '”'
    await start(chosen.deviceId)
  } catch (e) { hint('No picture: ' + e.message + '. Allow the browser to use the camera and reload the page.') }
}
async function start(id) {
  stream?.getTracks().forEach(t => t.stop())
  stream = await navigator.mediaDevices.getUserMedia({ video: { deviceId: { exact: id }, width: { ideal: 1920 }, height: { ideal: 1080 } } })
  stream.getVideoTracks()[0].onended = () => { $('video').srcObject = null; seen(false); hint('The capture card was disconnected.') }
  $('video').srcObject = stream; hint(''); seen(true)
}

// ---- start
document.body.classList.add(app ? 'app' : 'browser')
if (mode) document.body.classList.add(mode)
$('fixCamera').onclick = $('guideFix').onclick = () => openSetup('patch', 'prepare')
$('unfixCamera').onclick = () => openSetup('restore', 'prepare')
$('resetKeys').onclick = () => { prefs.keys = {}; keep('keys'); showKeys() }
$('version').textContent = app?.version ? 'Version ' + app.version : 'In the browser'
startIntro(); go(mode ? 'live' : 'home'); look(); level(0); showKeys()
if (app) {
  for (const id of ['mirrorH', 'mirrorV', 'rotate', 'open', 'quit', 'selfView', 'login', 'tablet', 'chooseFolder', 'updates', 'checkUpdates']) $(id).onclick = () => tell(id)
  $('quickTablet').onclick = () => tell('tablet'); $('quickSelf').onclick = () => tell('selfView')
  $('displayWindow').onclick = () => tell('prompterWindow')
  $('play').onclick = $('quickPlay').onclick = play
  $('speed').oninput = () => tell('speed', +$('speed').value); $('size').oninput = () => tell('size', +$('size').value)
  $('card').onchange = () => { tell('card', $('card').value); $('card').blur() }
  $('microphone').onchange = () => { tell('microphone', $('microphone').value); $('microphone').blur() }
  // The window has no title bar of its own: its top edge moves it
  const edge = e => !mode && e.clientY < 64 && !e.target.closest('button, input, select, textarea, #viewerBar, canvas[role=slider]') && !$('viewer').open && (page !== 'live' || zoom === 1)
  document.addEventListener('pointerdown', e => { if (edge(e)) tell('drag') })
  document.addEventListener('dblclick', e => { if (edge(e)) tell('zoom') })
  tell('hello'); animate(); frames()
} else {
  setInterval(() => { const v = $('video'), c = $('homeFrame'); if (page === 'home' && !document.hidden && v.videoWidth) { c.width = v.videoWidth; c.height = v.videoHeight; c.getContext('2d').drawImage(v, 0, 0) } }, 40)
  $('card').onchange = () => { if ($('card').value) { localStorage.source = $('card').value; start($('card').value).catch(e => hint('No picture: ' + e.message)) } }
  if (navigator.mediaDevices) { navigator.mediaDevices.ondevicechange = () => { if (!stream?.active) preview() }; preview() }
}
addEventListener('load', refresh)
