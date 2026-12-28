// The editor's controls. What a picture looks like is decided in compose.js.
const make = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e }
const symbol = name => { const span = document.createElement('span'); span.innerHTML = `<svg><use href="#i-${name}"/></svg>`; return span.firstChild }
const STARTERS = [['Original', {}], ['White frame', { frame: 'even', width: 5 }], ['Instant film', { frame: 'instant', width: 6, lut: 'Soft warm', grain: 18 }],
  ['Story', { format: '9:16', fit: 'fit', paper: '#000000', frame: 'even', width: 6 }]].map(([name, edit]) => ({ name, edit, starter: true }))
const SIZES = [['social', '1080'], ['large', '2160'], ['full', 'Full']]
const PAPERS = [['White', '#ffffff'], ['Black', '#000000'], ['Paper', '#f1ede4'], ['Grey', '#c9cacd'], ['Night blue', '#1c2740']]
const INKS = [['White', '#ffffff'], ['Black', '#000000'], ['Yellow', '#ffd84d'], ['Red', '#ff4238'], ['Blue', '#2f5bff']]
let photo = null, edit = structuredClone(PLAIN), chosen = -1, grader, past = [], comparing = false, waiting = 0, settling
const sync = []                 // brings every control in line with the edit
const plain = (e, without = ['box']) => JSON.stringify(e, (key, v) => without.includes(key) ? undefined : v)
const own = ['box', 'zoom', 'panX', 'panY']         // belongs to one photo, never to a style

const cubes = new Map([['', null]])
async function lutOf(name) {
  if (cubes.has(name)) return cubes.get(name)
  if (OWN[name]) cubes.set(name, bake(OWN[name]))
  else {
    const r = await fetch('/lut/' + encodeURIComponent(name))
    if (!r.ok) throw new Error(`The LUT ${name.replace(/\.cube$/i, '')} is not there any more.`)
    cubes.set(name, parseCube(await r.text()))
  }
  return cubes.get(name)
}

function shrink(image, most) {
  const by = Math.min(1, most / Math.max(image.width, image.height)), c = make('canvas', { width: Math.round(image.width * by), height: Math.round(image.height * by) }), paint = c.getContext('2d')
  paint.imageSmoothingQuality = 'high'; paint.drawImage(image, 0, 0, c.width, c.height)
  return c
}
async function openEditor(f) {
  grader ||= Grader()
  if (!grader) return toast('This browser cannot edit pictures, WebGL 2 is missing.', true)
  try {
    const url = encodeURIComponent(f.name), r = await fetch(/\.jpe?g$/i.test(f.name) ? '/media/' + url : `/preview/${url}?large`)
    if (!r.ok) throw new Error('This photo cannot be opened.')
    const blob = await r.blob(), full = await createImageBitmap(blob)
    photo = { name: f.name, blob, width: full.width, height: full.height, view: shrink(full, 2600), thumb: shrink(full, 360) }
    full.close()
  } catch (e) { return toast(e.message || 'This photo cannot be opened.', true) }
  edit = { ...structuredClone(PLAIN), ...prefs.frame, ...structuredClone(prefs.edits[f.name] || {}) }
  chosen = -1; past = [plain(edit)]
  $('viewer').close(); go('editor'); tiles(); edited()
}

// ---- drawing
const shown = () => comparing ? PLAIN : edit
function draw() {
  waiting ||= requestAnimationFrame(async () => {
    waiting = 0
    if (page !== 'editor' || !photo) return
    const e = shown(), sheet = $('sheet'), plan = layout(e, photo.width / photo.height)
    const w = Math.max(80, Math.min(sheet.clientWidth - 2, (sheet.clientHeight - 2) * plan.ratio)), c = $('picture')
    if (!cubes.has(e.lut)) lutOf(e.lut).then(draw, error => { toast(error.message, true); edit.lut = ''; edited() })
    compose(grader, c, photo.view, e, cubes.get(e.lut), Math.round(w * (devicePixelRatio || 1)), plan)
    Object.assign($('paper').style, { width: w + 'px', height: w / plan.ratio + 'px' })
    const t = edit.texts[chosen], box = !comparing && t?.box
    $('held').hidden = !box
    if (box) ['left', 'top', 'width', 'height'].forEach((side, i) => $('held').style[side] = box[i] * 100 + '%')
  })
}
new ResizeObserver(draw).observe($('sheet'))
function edited() {
  for (const step of sync) step()
  draw(); clearTimeout(settling); settling = setTimeout(remember, 350)
}
function remember() {
  const now = plain(edit)
  if (now === past.at(-1)) return
  past.push(now); past = past.slice(-100)
  const { [photo.name]: _, ...others } = prefs.edits
  prefs.edits = Object.fromEntries([...Object.entries(others), [photo.name, JSON.parse(now)]].slice(-200))
  keep('edits'); $('undo').disabled = false
}
function undo() {
  clearTimeout(settling); remember()
  if (past.length < 2) return
  past.pop(); edit = JSON.parse(past.at(-1)); chosen = Math.min(chosen, edit.texts.length - 1)
  edited()
}
sync.push(() => $('undo').disabled = past.length < 2 && plain(edit) === past[0])

// ---- pieces of the panel
function slide(into, label, [min, max, step], read, write, unit = '', rest) {
  const out = make('output'), input = make('input', { type: 'range', min, max, step }), row = make('label', { className: 'slide' }, make('span', { textContent: label }), out, input)
  input.oninput = () => { write(+input.value); edited() }
  if (rest !== undefined) row.ondblclick = () => { write(rest); edited() }
  sync.push(() => { const v = read(); if (v === undefined) return; input.value = v; out.textContent = (min < 0 && v > 0 ? '+' : '') + v + unit })
  $(into).append(row)
}
function swatches(into, label, colours, read, write) {
  const pick = value => { write(value); edited() }
  const any = make('input', { type: 'color', title: 'Any colour' }); any.setAttribute('aria-label', label + ', any colour'); any.oninput = () => pick(any.value)
  const buttons = colours.map(([name, value]) => { const b = make('button', { type: 'button', title: name, value, onclick: () => pick(value) }); b.style.background = value; b.setAttribute('aria-label', `${label} ${name}`); return b })
  $(into).append(...buttons, any)
  sync.push(() => { const now = read(); for (const b of buttons) b.setAttribute('aria-pressed', b.value === now); if (now) any.value = now; any.classList.toggle('used', !!now && !colours.some(c => c[1] === now)) })
}
function choose(id, options, read, write) { const show = segment(id, options, v => { write(v); edited() }); sync.push(() => show(read())) }
function tile(name, image, pressed, pick, drop) {
  const c = make('canvas', { width: 264, height: 176 }), b = make('button', { type: 'button', onclick: pick }, c, make('span', { textContent: name })), box = make('div', { className: 'tile' }, b)
  image(c)
  if (drop) { const x = make('button', { type: 'button', className: 'icon', title: 'Delete', onclick: drop }, symbol('close')); x.setAttribute('aria-label', 'Delete ' + name); box.append(x) }
  box.show = () => b.setAttribute('aria-pressed', pressed())
  return box
}
const centred = (c, image) => { const by = Math.min(c.width / image.width, c.height / image.height), w = image.width * by, h = image.height * by; c.getContext('2d').drawImage(image, (c.width - w) / 2, (c.height - h) / 2, w, h) }

// ---- style and LUT tiles, drawn from the photo itself
const like = style => plain({ ...PLAIN, ...style.edit }, own) === plain({ ...PLAIN, ...edit }, own)
function wearStyle(style) {
  const { zoom, panX, panY } = edit
  edit = { ...structuredClone(PLAIN), ...structuredClone(style.edit), zoom, panX, panY }; chosen = -1; edited()
}
function tiles() {
  if (!photo) return
  const small = async (c, e) => {
    let lut = null
    try { lut = await lutOf(e.lut) } catch { /* deleted: the tile shows the style without it */ }
    const out = make('canvas'), full = { ...structuredClone(PLAIN), ...structuredClone(e) }, plan = layout(full, photo.width / photo.height)
    compose(grader, out, photo.thumb, full, lut, Math.round(Math.min(264, 176 * plan.ratio)), plan); centred(c, out); draw()
  }
  $('styles').replaceChildren(...[...STARTERS, ...prefs.styles].map(style => tile(style.name, c => small(c, { lut: '', ...style.edit }), () => like(style), () => wearStyle(style),
    !style.starter && (() => { prefs.styles = prefs.styles.filter(s => s.name !== style.name); keep('styles'); tiles(); edited() }))))
  const look = lut => c => { const by = layout({ ...PLAIN, format: '3:2' }, photo.width / photo.height); small(c, { lut, format: '3:2' }) }
  $('luts').replaceChildren(...['', ...Object.keys(OWN), ...luts].map(lut => tile(lut.replace(/\.cube$/i, '') || 'None', look(lut), () => edit.lut === lut, () => { edit.lut = lut; edited() },
    luts.includes(lut) && (async () => { try { await api('droplut', { name: lut }) } catch (e) { return toast(e.message, true) } if (edit.lut === lut) edit.lut = ''; cubes.delete(lut); await recall(); edited() }))))
  for (const t of all('.tile')) t.show()
}
sync.push(() => { for (const t of all('.tile')) t.show() })
$('saveStyle').onsubmit = e => {
  e.preventDefault()
  const name = $('styleName').value.trim()
  if (!name) return
  if (STARTERS.some(s => s.name === name)) return toast(name + ' is built in. Choose another name.', true)
  prefs.styles = [...prefs.styles.filter(s => s.name !== name), { name, edit: JSON.parse(plain(edit, own)) }]
  keep('styles'); $('styleName').value = ''; tiles(); edited(); toast(name + ' is saved as a style')
}
async function addLuts(files) {
  let last
  for (const file of files) try {
    if (!/\.cube$/i.test(file.name)) throw new Error(file.name + ' is not a .cube LUT.')
    const text = await file.text(); parseCube(text)
    const r = await fetch('/api/add?' + encodeURIComponent(file.name), { method: 'POST', headers: { 'Content-Type': 'application/x-cube' }, body: text }), data = await r.json()
    if (!r.ok) throw new Error(data.error)
    last = data.name
  } catch (e) { toast(e.message, true) }
  if (!last) return
  await recall()
  if (photo) { edit.lut = last; edited() }
  toast(last.replace(/\.cube$/i, '') + ' is added')
}
$('addLut').onclick = () => $('lutFile').click()
$('lutFile').onchange = async () => { await addLuts([...$('lutFile').files]); $('lutFile').value = '' }
document.addEventListener('dragover', e => e.preventDefault())
document.addEventListener('drop', e => { e.preventDefault(); if (e.dataTransfer.files.length) addLuts([...e.dataTransfer.files]) })

// ---- the four tabs
const showTab = segment('tab', [['style', 'Style'], ['colour', 'Colour'], ['frame', 'Frame'], ['text', 'Text']], v => openTab(v))
function openTab(name) { showTab(name); for (const s of all('[data-tab]')) s.hidden = s.dataset.tab !== name }
openTab('style')
slide('strength', 'Strength', [0, 100, 1], () => edit.strength, v => edit.strength = v, ' %', 100)
sync.push(() => $('strength').hidden = !edit.lut)
for (const [key, label, min, max] of ADJUST) slide('adjust', label, [min, max, 1], () => edit[key], v => edit[key] = v, '', 0)

choose('format', FORMATS, () => edit.format, v => edit.format = v)
choose('fit', [['fill', 'Fill'], ['fit', 'Whole photo']], () => edit.fit, v => edit.fit = v)
sync.push(() => $('fitRow').hidden = edit.format === 'orig')
slide('zoomRow', 'Zoom', [1, 4, 0.05], () => edit.zoom || 1, v => edit.zoom = v, '×', 1)
choose('frameKind', [['none', 'None'], ['even', 'Even'], ['instant', 'Instant']], () => edit.frame, v => edit.frame = v)
slide('widthRow', 'Width', [0.5, 25, 0.5], () => edit.width, v => edit.width = v, ' %')
swatches('papers', 'Frame', PAPERS, () => edit.paper, v => edit.paper = v)
const frameOf = e => ({ frame: e.frame, width: e.width, paper: e.paper })
sync.push(() => {
  $('widthRow').hidden = edit.frame === 'none'
  $('papers').hidden = edit.frame === 'none' && !(edit.format !== 'orig' && edit.fit === 'fit')
  $('standard').disabled = edit.frame === 'none' && !prefs.frame
  $('standard').setAttribute('aria-checked', !!prefs.frame && plain(prefs.frame) === plain(frameOf(edit)))
  $('standardText').textContent = !prefs.frame ? 'New edits start with this frame' : `Now ${prefs.frame.frame}, ${prefs.frame.width} %, ${(PAPERS.find(p => p[1] === prefs.frame.paper)?.[0] || prefs.frame.paper).toLowerCase()}`
})
$('standard').onclick = () => { prefs.frame = $('standard').getAttribute('aria-checked') === 'true' || edit.frame === 'none' ? false : frameOf(edit); keep('frame'); edited() }

const text = () => edit.texts[chosen]
$('addText').onclick = () => {
  edit.texts.push({ text: 'Your text', x: 0.5, y: 0.82, size: 7, font: text()?.font || 'Sans', align: 'center', ink: text()?.ink || '#ffffff', plate: false })
  chosen = edit.texts.length - 1; edited(); $('words').focus(); $('words').select()
}
$('words').oninput = () => { text().text = $('words').value; edited() }
$('font').replaceChildren(...Object.keys(FONTS).map(name => new Option(name, name)))
$('font').onchange = () => { text().font = $('font').value; edited() }
slide('textSize', 'Size', [2, 30, 0.5], () => text()?.size, v => text().size = v, ' %')
choose('align', [['left', 'Left'], ['center', 'Centre'], ['right', 'Right']], () => text()?.align, v => text().align = v)
swatches('inks', 'Text', INKS, () => text()?.ink, v => text().ink = v)
$('plate').onclick = () => { text().plate = !text().plate; edited() }
const dropText = () => { edit.texts.splice(chosen, 1); chosen = -1; edited() }
$('dropText').onclick = dropText
sync.push(() => {
  const t = text()
  $('textEdit').hidden = !t; $('noText').hidden = edit.texts.length > 0
  $('textList').replaceChildren(...edit.texts.map((x, i) => { const b = make('button', { type: 'button', textContent: x.text.split('\n')[0] || 'Empty', onclick: () => { chosen = i; edited() } }); b.setAttribute('aria-pressed', i === chosen); return b }))
  if (!t) return
  if (document.activeElement !== $('words') || $('words').value !== t.text) $('words').value = t.text
  $('font').value = t.font; $('plate').setAttribute('aria-checked', !!t.plate)
})

// ---- on the picture: drag text, drag the photo inside its frame, pinch or scroll to zoom
let grip = null
$('paper').onpointerdown = e => {
  const r = $('paper').getBoundingClientRect(), x = (e.clientX - r.x) / r.width, y = (e.clientY - r.y) / r.height
  chosen = edit.texts.findLastIndex(({ box }) => box && x >= box[0] && x <= box[0] + box[2] && y >= box[1] && y <= box[1] + box[3])
  if (chosen >= 0) openTab('text')
  $('paper').setPointerCapture(e.pointerId); grip = { x: e.clientX, y: e.clientY, r, t: text() && { x: text().x, y: text().y }, pan: [edit.panX ?? 0.5, edit.panY ?? 0.5] }
  edited()
}
$('paper').onpointermove = e => {
  if (!grip) return
  const dx = (e.clientX - grip.x) / grip.r.width, dy = (e.clientY - grip.y) / grip.r.height, limit = v => Math.max(0, Math.min(1, v))
  if (grip.t) {
    const snap = v => Math.abs(v - 0.5) < 0.012 ? 0.5 : limit(v)
    text().x = snap(grip.t.x + dx); text().y = snap(grip.t.y + dy)
    $('midX').hidden = text().x !== 0.5; $('midY').hidden = text().y !== 0.5
  } else {
    const plan = layout(edit, photo.width / photo.height), [, , cw, ch] = plan.crop
    if (cw < 1) edit.panX = limit(grip.pan[0] - dx / plan.w * cw / (1 - cw))
    if (ch < 1) edit.panY = limit(grip.pan[1] - dy / plan.h * ch / (1 - ch))
  }
  edited()
}
$('paper').onpointerup = $('paper').onpointercancel = () => { grip = null; $('midX').hidden = $('midY').hidden = true }
$('paper').addEventListener('wheel', e => { e.preventDefault(); edit.zoom = Math.round(Math.max(1, Math.min(4, (edit.zoom || 1) * Math.exp(-e.deltaY / (e.ctrlKey ? 100 : 400)))) * 100) / 100; edited() }, { passive: false })
document.addEventListener('keydown', e => {
  if (page !== 'editor') return
  const typing = /^(TEXTAREA|INPUT|SELECT)$/.test(e.target.tagName) && e.target.type !== 'range'
  if (e.metaKey && e.code === 'KeyS') { e.preventDefault(); return $('savePicture').click() }
  if (typing) { if (e.code === 'Escape') e.target.blur(); return }
  if (e.metaKey && e.key === 'z') { e.preventDefault(); return undo() }
  if (e.code === 'Escape') { if (chosen >= 0) { chosen = -1; edited() } else go('library') }
  const by = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.code]
  if (chosen < 0 || e.target.type === 'range') return
  if (by) { e.preventDefault(); text().x = Math.max(0, Math.min(1, text().x + by[0] * 0.005)); text().y = Math.max(0, Math.min(1, text().y + by[1] * 0.005)); edited() }
  if (['Backspace', 'Delete'].includes(e.code)) { e.preventDefault(); dropText() }
})

// ---- saving
function measure() {
  const plan = layout(edit, photo.width / photo.height), short = { social: 1080, large: 2160 }[prefs.size]
  let w = short ? (plan.ratio < 1 ? short : short * plan.ratio) : photo.width * plan.crop[2] / plan.w
  w *= Math.min(1, 10000 / Math.max(w, w / plan.ratio))
  return [Math.round(w), Math.round(Math.round(w) / plan.ratio)]
}
choose('sizeKind', SIZES, () => prefs.size, v => { prefs.size = v; keep('size') })
sync.push(() => { if (photo) $('pixels').textContent = measure().join(' × ') })
$('undo').onclick = undo
$('backToLibrary').onclick = () => go('library')
const compare = on => { comparing = on; draw() }
$('compare').onpointerdown = () => compare(true)
$('compare').onpointerup = $('compare').onpointerleave = $('compare').onblur = () => comparing && compare(false)
$('compare').onkeydown = e => { if (['Space', 'Enter'].includes(e.code)) { e.preventDefault(); compare(true) } }
$('compare').onkeyup = () => compare(false)
$('savePicture').onclick = async () => {
  const button = $('savePicture')
  if (button.disabled) return
  button.disabled = true; button.textContent = 'Saving ...'
  try {
    const lut = await lutOf(edit.lut), full = await createImageBitmap(photo.blob), out = make('canvas')
    compose(grader, out, Math.max(full.width, full.height) > grader.most ? shrink(full, grader.most) : full, structuredClone(edit), lut, measure()[0])
    full.close(); draw()
    const blob = await new Promise(done => out.toBlob(done, 'image/jpeg', 0.94))
    if (!blob) throw new Error('The picture is too large to save. Choose a smaller size.')
    const name = photo.name.replace(/\.[^.]+$/, '').replace(/ edit( \d+)?$/, '') + ' edit.jpg'
    const r = await fetch('/api/add?' + encodeURIComponent(name), { method: 'POST', headers: { 'Content-Type': 'image/jpeg' }, body: blob }), data = await r.json()
    if (!r.ok) throw new Error(data.error)
    toast('Saved ' + data.name)
  } catch (e) { toast(e.message, true) }
  button.disabled = false; button.textContent = 'Save picture'
}
