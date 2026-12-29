// The one-time change of the camera's firmware, step by step. a6000_hdmi.py does the work, this page explains and follows it.
const wizard = { step: 'ask', goal: 'patch', ticks: new Set(), started: false }
const STEPS = {
  ask: {
    title: 'Does your A6000 start with an old photo?',
    text: 'With HDMI plugged in, it opens playback, and only a half press of the shutter button brings the live picture. Halfpress can change that once, inside the camera. After that it starts live, and the cable can stay in.',
    note: 'Not sure? Connect the capture card, switch the camera on and look at the picture in Live.',
    go: 'Fix my camera', then: () => step('prepare'), other: 'My camera is fine', leave: () => finish(),
  },
  prepare: {
    title: 'Get the camera ready',
    list: [['version', 'Firmware 3.21', 'On the camera under MENU, Setup, Version. An older one needs Sony’s update first.'],
      ['battery', 'Battery full, memory card out', 'It must not run empty while Halfpress is writing.'],
      ['hdmi', 'HDMI unplugged', 'Only the USB cable stays in.'],
      ['storage', 'USB Connection: Mass Storage', 'MENU, Setup. Then connect the camera to this Mac by USB. This step ticks itself off.']],
    note: 'Halfpress changes two bytes of the firmware. If that goes wrong, the camera may not start again. You do this at your own risk. A full backup comes first, and only the ILCE-6000 is accepted.',
  },
  backup: { title: 'Backing up the camera', text: 'Takes about two minutes. This only reads.' },
  write: {
    title: 'The backup is saved', text: 'It brings the camera back to its original state if you ever want that. Copy it to a second place, but do not share it: it holds the serial number and the settings of your camera.',
    list: [['storage', 'Camera connected again', 'If its screen stays dark, switch it off and on. Leave it on Mass Storage.']],
    note: 'The next step writes to the camera and takes about a minute. Do not touch the camera or the cable until it is finished.',
    other: 'Show the backup', leave: () => act('setup', { mode: 'show' }),
  },
  patch: { title: 'Changing the camera', text: 'Halfpress compares the whole firmware with your backup, writes, and reads everything back.' },
  restore: { title: 'Bringing the original back', text: 'Halfpress compares the whole firmware with your backup, writes, and reads everything back.' },
  done: {
    title: 'Done. Your A6000 starts live now.', go: 'Connect the camera', then: () => finish(),
    list: [['1', 'Restart the camera', 'Unplug USB, switch it off and take the battery out for 10 seconds. Start it once without HDMI.'],
      ['2', 'USB Connection: PC Remote', 'Under MENU, Setup. That is how Halfpress controls the camera.'],
      ['3', 'HDMI Info. Display: Off', 'Also under MENU, Setup. It keeps the camera’s symbols out of the picture.'],
      ['4', 'Plug in HDMI and USB', 'Both can stay in from now on.']],
  },
  failed: {},
}
const WORK = { undefined: ['Confirm with your Mac password', 'If macOS asks whether Halfpress may use a removable volume, allow it: that is your camera.'],
  confirm: ['Now press OK on the camera', 'Its screen asks whether to start the update. That is Halfpress: nothing gets updated, the camera only has to switch to this mode. It waits three minutes.'], look: ['Checking the firmware'], backup: ['Backing up the camera'],
  read: ['Comparing with the backup'], write: ['Writing. Do not touch the camera.'], verify: ['Checking what was written. Do not touch the camera.'] }
const again = 'Try again', close = 'Close'
const RESULTS = {
  cancelled: ['No password, nothing changed', 'Halfpress needs it because macOS does not release the camera otherwise. It goes to macOS only.', again],
  access: ['macOS did not give access to the camera', 'Open System Settings, Privacy & Security, Files & Folders, and switch on Removable Volumes for Halfpress. Then switch the camera off and on and try again. Nothing was written.', again],
  timeout: ['The camera is still waiting for your OK', 'Switch it off and on. Then try again, and press OK on the camera when it asks. Nothing was written.', again],
  patched: ['This camera already shows the live picture', 'It has the change already. There is nothing to do.', close, () => finish()],
  model: ['This camera is not supported', 'The change only fits the ILCE-6000 with firmware 3.21. Nothing was written.', close],
  unknown: ['This firmware is not the original 3.21', 'Something else was changed in this camera, so Halfpress does not touch it. Nothing was written.', close],
  nobackup: ['No backup of this camera yet', 'The saved backup belongs to another A6000. Nothing was written.', 'Back up this camera', () => work('backup')],
  undone: ['The change did not work', 'Halfpress has put the original back and checked it. The camera is as it was.', close],
  halt: ['Leave the camera on and USB connected', 'The camera could not be read back correctly after writing. Switching it off now could stop it from starting again. Save this text and ask for help before you do anything else.', null],
  failed: ['That did not work', 'Switch the camera off and on, check the USB cable, and try again.', again],
}

function step(name) { wizard.step = name; showSetup() }
function openSetup(goal, name) { Object.assign(wizard, { goal, step: name, ticks: new Set(), open: true }); go('live'); showSetup(); $('setupGo').focus() }
function finish() {
  if (wizard.goal === 'patch' && wizard.step === 'done') { prefs.worked = 'ask'; keep('worked') }        // Home asks once the live picture is there
  prefs.setup = 'done'; keep('setup'); wizard.open = false; guideAsked = !state.connected; if (state.connected) go('home'); else show()
}
function later() { wizard.open = false; prefs.setup ||= 'later'; keep('setup'); show() }
async function work(mode) {
  if (state.setup?.busy) return
  wizard.started = busy = true; step(mode)       // busy: answers from before the start do not count
  try { state = await api('setup', { mode }) } catch (e) { toast(e.message, true); step('prepare') }
  wizard.started = busy = false; show()
}
/** The next step after one that ran in the camera program */
function follow(run) {
  if (wizard.started || run.busy || !['backup', 'patch', 'restore'].includes(wizard.step)) return
  if (run.mode !== wizard.step) return step('prepare')      // the program was restarted in between
  if (run.result !== 'ok') { wizard.failed = { result: run.result, mode: run.mode, text: run.text }; wizard.step = 'failed' }
  else if (run.mode === 'backup') wizard.step = 'write'
  else wizard.step = 'done'
}

function showSetup() {
  const run = state.setup
  $('fixCamera').parentElement.parentElement.hidden = $('guideFix').hidden = !run
  $('unfixCamera').hidden = !run?.backup
  // What the camera program says comes first, also after this page was closed or the app was restarted
  if (run?.busy && !wizard.started) Object.assign(wizard, { open: true, step: run.mode, goal: run.mode === 'restore' ? 'restore' : 'patch' })
  if (run?.result === 'halt' && !run.busy && !wizard.started) {
    if (wizard.failed?.result !== 'halt') setTimeout(() => go('live'))
    Object.assign(wizard, { open: true, step: 'failed', failed: run })
  }
  const open = !mode && !!run && !!wizard.open
  $('setup').hidden = !open
  document.body.classList.toggle('settingUp', open)
  if (!open) return
  follow(run)
  let now = STEPS[wizard.step]
  const working = wizard.started || run.busy, restore = wizard.goal === 'restore'
  if (wizard.step === 'prepare') {
    const next = restore ? 'restore' : run.backup ? 'patch' : 'backup'
    now = { ...now, go: { restore: 'Bring the original back', patch: 'Change the camera', backup: 'Back up the camera' }[next], then: () => work(next) }
  }
  if (wizard.step === 'write') now = { ...now, go: 'Change the camera', then: () => work('patch') }
  if (wizard.step === 'done' && restore) now = { ...now, title: 'Done. The camera is back to the original.', list: now.list.slice(0, 1), go: close }
  if (wizard.step === 'failed') {
    const { result, mode: tried, text } = wizard.failed, [title, words, button, then] = RESULTS[result] || RESULTS.failed
    now = { title, text: words, log: ['failed', 'halt', 'unknown', 'model', 'undone'].includes(result) ? text : '', go: button,
      then: then || (button === again ? () => step(tried === 'patch' && run.backup ? 'write' : 'prepare') : later) }
  }
  const [title, hint] = state.gone ? ['Leave the camera on and USB connected', 'The camera program stopped, but the work on the camera goes on. Quit Halfpress and open it again to see how it ends.']
    : working ? WORK[wizard.started ? undefined : run.step ?? undefined] || [now.title] : [now.title]
  write('setupTitle', title)
  write('setupText', hint || now.text || '')
  write('setupNote', working ? '' : now.note || ''); $('setupNote').hidden = working || !now.note
  write('setupLog', now.log || ''); $('setupLog').hidden = !now.log
  $('setupBar').hidden = !working
  if (run.total && working) { $('setupBar').max = run.total; $('setupBar').value = Math.min(run.done, run.total * 0.99) } else $('setupBar').removeAttribute('value')
  $('setupPictures').hidden = wizard.step !== 'ask'

  const list = working ? [] : now.list || [], key = wizard.step + working
  if ($('setupList').dataset.key !== key) {
    $('setupList').dataset.key = key
    $('setupList').replaceChildren(...list.map(([id, name, words]) => {
      const row = document.createElement('li'), label = document.createElement('label'), box = Object.assign(document.createElement('input'), { type: 'checkbox', checked: wizard.ticks.has(id), disabled: id === 'storage' })
      box.dataset.id = id
      box.onchange = () => { wizard.ticks[box.checked ? 'add' : 'delete'](id); showSetup() }
      const words2 = document.createElement('span')
      words2.append(Object.assign(document.createElement('b'), { textContent: name }), words)
      label.append(box, words2); row.append(label)
      return row
    }))
  }
  // The list stays when the same step opens again, but its ticks start over
  for (const box of $('setupList').querySelectorAll('[data-id]')) box.checked = box.dataset.id === 'storage' ? run.storage : wizard.ticks.has(box.dataset.id)
  const ready = wizard.step === 'done' || list.every(([id]) => id === 'storage' ? run.storage : wizard.ticks.has(id))
  $('setupGo').hidden = working || !now.go; write('setupGo', now.go || ''); $('setupGo').disabled = !ready; $('setupGo').onclick = now.then || null
  $('setupOther').hidden = working || !now.other; write('setupOther', now.other || ''); $('setupOther').onclick = now.leave || null
  $('setupLater').hidden = working || !(['prepare', 'write'].includes(wizard.step) || now.go === again); $('setupLater').onclick = later
}
