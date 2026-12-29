// What could spoil the next call, each with a way to fix it. Home shows only what needs a look.
const SAFE = { 50: ['1/25', '1/50', '1/100'], 60: ['1/30', '1/60', '1/125'] }       // shutter speeds that do not flicker
/** `auto`: the camera sets the shutter itself in this mode. `fine` holds what the user has waved through: a warning comes back when its value changes */
function checks({ battery, shutter, focusMode, light, mains, worked, auto, ratio, mode }, fine = {}) {
  const movie = /^Movie/.test(mode || ''), photo = !!mode && !movie
  const fast = /^1\/(\d+)$/.exec(shutter || '')?.[1] > 25 && !SAFE[mains].includes(shutter)
  const slow = /"$/.test(shutter || '') || /^1\/(\d+)$/.exec(shutter || '')?.[1] < 25
  return [
    battery >= 0 && battery <= 30 && { id: 'battery', title: `Battery at ${battery} %`, text: 'Charge or change it before a long call.' },
    light < 55 && { id: 'light', title: 'The middle of the picture is dark', text: 'Add light, or open the aperture.', go: 'Change' },
    light > 215 && { id: 'light', title: 'The middle of the picture is very bright', text: 'Close the aperture, or use a faster shutter.', go: 'Change' },
    fast && auto && { id: 'shutter', title: 'The picture can flicker under lamps', text: `The camera picks the shutter speed itself. ${movie ? 'Set Movie to Manual Exposure in the camera menu' : 'Turn the mode dial to S or M'} and use ${SAFE[mains].slice(1).join(' or ')}.`, value: 'auto' },
    fast && !auto && { id: 'shutter', title: `Shutter ${shutter} can flicker`, text: `Under lamps, use ${SAFE[mains].slice(1).join(' or ')}. Daylight is fine.`, go: 'Change', value: shutter },
    slow && { id: 'slow', title: `Movement blurs at ${shutter}`, text: 'Raise ISO or set it to Auto, so that the shutter can be faster.', go: 'Change' },
    focusMode === 1 && { id: 'focus', title: movie ? 'Focus is locked' : 'Focus is manual', text: movie ? 'It does not follow you. Click AFL under Live for AF-C.' : 'It does not follow you. Check that your face is sharp.', go: 'Look', value: movie ? 'MF Movie' : 'MF' },
    photo && { id: 'movie', title: 'Movie gives a sharper picture', text: 'For calls, turn the mode dial on the camera to Movie. For photos, turn it back.', value: 'photo' },
    photo && fine.movie && ratio === 1 && { id: 'bars', title: 'Black bars left and right', text: 'A 16:9 picture fills the call. JPEG photos then become 16:9 too.', go: 'Use 16:9', value: '3:2' },
    { id: 'symbols', title: 'Camera symbols in the picture?', text: 'Set HDMI Info. Display to Off, under MENU, Setup.', value: 'off', ok: 'Picture is clean' },
    worked === 'ask' && { id: 'worked', title: 'Does your camera start live now?', text: 'A short report helps others decide. You check it on GitHub before you send it.', go: 'Report it' },
  ].filter(c => c && !(c.value && fine[c.id] === c.value))
}
/** Average brightness, 0 to 255, of the middle of the picture, where the face is */
// ponytail: an average, not a face. If it warns too often with dark clothes or a bright wall, find the face with Vision in the app.
const spot = Object.assign(typeof document === 'undefined' ? {} : document.createElement('canvas'), { width: 16, height: 16 })
function brightness(canvas) {
  const paint = spot.getContext('2d', { willReadFrequently: true }), { width: w, height: h } = canvas
  paint.drawImage(canvas, w * 0.32, h * 0.15, w * 0.36, h * 0.7, 0, 0, 16, 16)
  const data = paint.getImageData(0, 0, 16, 16).data
  let sum = 0
  for (let i = 0; i < data.length; i += 4) sum += data[i] * 0.2126 + data[i + 1] * 0.7152 + data[i + 2] * 0.0722
  return sum / 256
}
