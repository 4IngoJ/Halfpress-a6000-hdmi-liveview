// The first start: what Halfpress is for and what it can do. Settings show it again. After it come the camera setup and the connection guide.
const intro = { open: false, at: 0 }
const PAGES = [
  { picture: 'rig', title: 'Your A6000 as a webcam, live when you switch it on', text: 'No old photo at the start of a call, no half press to get rid of it. This is a setup that works well.',
    list: [['HDMI capture card', 'Carries the picture. Needed.'], ['USB cable', 'Carries the controls and your photos. Needed.'], ['Light above the camera', 'Optional, but it helps the most.'], ['Teleprompter and tablet', 'Optional, to read a script while you look into the lens.']] },
  { picture: 'live', title: 'Too dark? Change it while you talk', text: 'Leave the camera where it is. Click shutter, aperture, ISO or exposure here and turn the dial.',
    list: [['Looks', 'Save all camera settings under a name, one for daylight and one for the evening. ⌃⌥L switches, also during a call.'], ['View tools', 'Grid, histogram, focus peaking and zoom on the right. Only you see them.'], ['Zoom, Teams, OBS', 'Pick your capture card there as the camera. HDMI Info. Display: Off in the camera menu keeps its symbols out.']] },
  { picture: 'photos', title: 'It still takes photos, now straight to this Mac', text: 'Click the shutter button or press the space bar. The photo arrives in full size, RAW included, and appears in the Library.',
    list: [['Editor', 'Light, colour, LUTs, frames and text. Your original file stays as it is.'], ['Styles', 'Save what you did and use it on the next photo.'], ['Timer and interval', 'For photos of yourself, or one every few seconds.']] },
  { picture: 'script', title: 'Read your notes and look into the lens', text: 'The prompter scrolls your text at the speed you talk.', app: true,
    list: [['Second screen or tablet', 'An Android tablet by USB works too, also mirrored for teleprompter glass.'], ['From any app', 'Keys start the script or show your picture in a small window. Change them under Settings.']] },
]
const pages = () => PAGES.filter(p => app || !p.app)

function showIntro(at) {
  intro.at = at; intro.open = true
  const { picture, title, text, list } = pages()[at], last = at === pages().length - 1
  $('intro').hidden = false; document.body.classList.add('introducing')
  $('introPicture').src = `/ui/${picture}.webp`
  $('introTitle').textContent = title; $('introText').textContent = text
  $('introList').replaceChildren(...list.map(([name, words]) => {
    const row = document.createElement('div')
    row.append(Object.assign(document.createElement('dt'), { textContent: name }), Object.assign(document.createElement('dd'), { textContent: words }))
    return row
  }))
  $('introNext').textContent = !last ? 'Next' : prefs.setup ? 'Done' : 'Set up my camera'
  $('introBack').hidden = !at; $('introSkip').hidden = last
  $('introStep').textContent = `${at + 1} of ${pages().length}`
  $('introTitle').focus()
}
function closeIntro() {
  intro.open = false; $('intro').hidden = true; document.body.classList.remove('introducing')
  prefs.intro = 'done'; keep('intro')
  if (!wizard.open) firstStart()
  if (!wizard.open) go('home')
}
/** What a new user has not seen yet, one after the other */
function firstStart() {
  if (!prefs.intro) { go('live'); showIntro(0) }
  else if (!prefs.setup && state.setup) openSetup('patch', 'ask')
}

// ---- feedback: a link that fills in the issue form on GitHub. The user sends it there, so the app needs no account and no token.
const REPO = 'https://github.com/4IngoJ/Halfpress-a6000-hdmi-liveview'
let kind = 'problem'
/** Nothing here may say who or where the user is: issues are public */
const facts = () => [`Halfpress ${app?.version || 'in a browser'}`, app?.macOS && `macOS ${app.macOS}`,
  state.connected ? `Camera connected, mode ${state.mode}` : 'Camera not connected',
  mac?.picture?.width ? `Picture ${mac.picture.width} × ${mac.picture.height}, ${mac.picture.fps} fps` : 'No picture'].filter(Boolean).join('\n')
function issue(kind, text, details) {
  const words = text.trim(), line = words.split('\n')[0]
  return `${REPO}/issues/new?` + new URLSearchParams({ template: kind + '.yml', title: line.length > 70 ? line.slice(0, 69) + '…' : line, text: words, ...details && { details } })
}
function showFeedback() {
  const text = $('feedbackText').value, there = !!text.trim()
  $('feedbackDetails').textContent = facts(); $('feedbackDetails').hidden = !$('feedbackFacts').checked
  $('feedbackSend').setAttribute('aria-disabled', !there)
  if (there) $('feedbackSend').href = issue(kind, text, $('feedbackFacts').checked && facts())
  else $('feedbackSend').removeAttribute('href')
}

/** Called once, as soon as the page has everything else */
function startIntro() {
  $('introNext').onclick = () => intro.at < pages().length - 1 ? showIntro(intro.at + 1) : closeIntro()
  $('introBack').onclick = () => showIntro(intro.at - 1)
  $('introSkip').onclick = closeIntro
  $('showIntro').onclick = () => { go('live'); showIntro(0) }
  $('intro').onkeydown = e => {
    if (e.key === 'Escape') closeIntro()
    if (e.key === 'ArrowRight' && intro.at < pages().length - 1) showIntro(intro.at + 1)
    if (e.key === 'ArrowLeft' && intro.at) showIntro(intro.at - 1)
  }
  const mark = segment('feedbackKind', [['problem', 'Problem'], ['idea', 'Idea']], v => showKind(v))
  const showKind = v => {
    kind = v; mark(v)
    $('feedbackText').placeholder = v === 'problem' ? 'What did you do, and what happened instead?' : 'What would you like to do with Halfpress?'
    showFeedback()
  }
  $('feedbackText').oninput = $('feedbackFacts').onchange = showFeedback
  $('feedbackSend').onclick = () => { if (!$('feedbackSend').hasAttribute('href')) $('feedbackText').focus() }
  showKind('problem')
}
