// Every key can be changed. A key is the letter printed on it, so it is in the same place for the eye on every keyboard.
const ACTIONS = {               // name, original key, what it does, the button that names its key
  photo: ['Take photo', 'Space', () => $('shutter').click(), '#shutter'],
  record: ['Record', 'R', () => $('record').click(), '#record'],
  focus: ['Focus, held', 'A', null, '#focus'],
  shutter: ['Shutter', '1', () => pick(SHUTTER), '[data-code="53773"]'],
  aperture: ['Aperture', '2', () => pick(APERTURE), '[data-code="20487"]'],
  iso: ['ISO', '3', () => pick(ISO), '[data-code="53790"]'],
  exposure: ['Exposure compensation', '4', () => pick(EV), '[data-code="20496"]'],
  timer: ['Timer and recording', 'T', () => $('capture').togglePopover(), '[popovertarget=capture]'],
  looks: ['Looks', 'L', () => $('looks').togglePopover(), '[popovertarget=looks]'],
  settings: ['All camera settings', 'F', () => $('camera').togglePopover(), '[popovertarget=camera]'],
  clean: ['Picture only', 'D', () => clean(), '#clean'],
  grid: ['Grid', 'G', () => toggle('grid'), '[data-tool=grid]'],
  crop: ['Crop guide', 'C', () => crop(), '#crop'],
  histogram: ['Histogram', 'H', () => toggle('histogram'), '[data-tool=histogram]'],
  peaking: ['Focus peaking', 'P', () => toggle('peaking'), '[data-tool=peaking]'],
  zebra: ['Zebra', 'Z', () => toggle('zebra'), '[data-tool=zebra]'],
  mirror: ['Mirror this view', 'X', () => toggle('mirror'), '[data-tool=mirror]'],
  selfView: ['Floating self-view', 'V', () => app && tell('selfView'), '#selfView'],
}
const HOTKEYS = { photo: 'Take photo', record: 'Record', script: 'Start or pause the script', selfView: 'Floating self-view', look: 'Next look' }      // the Mac app keeps these
const keyFor = (id, own = prefs.keys) => own[id] || ACTIONS[id][1]
const keyOf = e => /^[a-z0-9]$/i.test(e.key) ? e.key.toUpperCase() : e.code.replace(/^(Key|Digit)/, '')
/** The keys after `id` got `key`. Whatever had it before takes the old one, so no key does two things. */
function assign(own, id, key) {
  const other = Object.keys(ACTIONS).find(other => other !== id && keyFor(other, own) === key), next = { ...own, [id]: key }
  if (other) next[other] = keyFor(id, own)
  for (const id in next) if (!ACTIONS[id] || next[id] === ACTIONS[id][1]) delete next[id]
  return next
}

let asking = null               // the button that waits for a key
function showKeys() {
  for (const id in ACTIONS) { const b = document.querySelector(ACTIONS[id][3]); b.dataset.title ??= b.title; b.title = `${b.dataset.title} (${keyFor(id)})` }
  const global = mac?.hotkeys || {}, shown = JSON.stringify([prefs.keys, global])
  $('quickKey').textContent = '⌃⌥' + (global.script || '')
  if ($('keys').dataset.shown === shown) return
  $('keys').dataset.shown = shown
  const row = (list, id, name, key) => {
    const line = document.createElement('div'), dd = document.createElement('dd'), b = Object.assign(document.createElement('button'), { textContent: key, onclick: () => ask(b) })
    Object.assign(b.dataset, { list, id }); b.setAttribute('aria-label', `${name}: ${key}. Change`)
    dd.append(b); line.append(Object.assign(document.createElement('dt'), { textContent: name }), dd)
    return line
  }
  $('keys').replaceChildren(...Object.entries(ACTIONS).filter(([id]) => app || id !== 'selfView').map(([id, [name]]) => row('keys', id, name, keyFor(id))))
  $('hotkeys').replaceChildren(...Object.entries(HOTKEYS).map(([id, name]) => row('hotkeys', id, name, '⌃⌥' + (global[id] || ''))))
  $('resetKeys').hidden = !Object.keys(prefs.keys).length
}
function ask(button) {
  stopAsking()
  asking = button; button.dataset.key = button.textContent; button.textContent = 'Press a key'; button.classList.add('asking')
}
function stopAsking() {
  if (asking) { asking.textContent = asking.dataset.key; asking.classList.remove('asking') }
  asking = null
}
addEventListener('pointerdown', e => { if (asking && e.target !== asking) stopAsking() }, true)
addEventListener('blur', stopAsking)
addEventListener('keydown', e => {
  if (!asking || ['Shift', 'Control', 'Alt', 'Meta', 'CapsLock'].includes(e.key)) return
  e.preventDefault(); e.stopPropagation()
  const { list, id } = asking.dataset, key = keyOf(e), global = list === 'hotkeys'
  if (e.key === 'Escape') return stopAsking()
  if (e.metaKey || e.ctrlKey || e.altKey) return toast(global ? 'Press the letter alone. ⌃⌥ is always part of it.' : 'Press the key alone, without ⌘, ⌃ or ⌥.', true)
  if (!(global ? /^[A-Z0-9]$/ : /^([A-Z0-9]|Space|F\d{1,2})$/).test(key)) return toast(global ? 'Use a letter or a number.' : 'Use a letter, a number, the space bar or F1 to F12.', true)
  stopAsking()
  if (global) return tell('hotkey', id + ' ' + key)
  prefs.keys = assign(prefs.keys, id, key); keep('keys'); showKeys()
  document.querySelector(`#keys [data-id=${id}]`).focus()
}, true)
