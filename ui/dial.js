// The curved scale of light bars. One step of the camera is one labelled mark; bars near the middle rise.
const TABLES = {
  0xd20d: ['30"', '25"', '20"', '15"', '13"', '10"', '8"', '6"', '5"', '4"', '3.2"', '2.5"', '2"', '1.6"', '1.3"', '1"', '0.8"', '0.6"', '0.5"', '0.4"',
    ...[3, 4, 5, 6, 8, 10, 13, 15, 20, 25, 30, 40, 50, 60, 80, 100, 125, 160, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000].map(n => '1/' + n)],
  0x5007: [1, 1.1, 1.2, 1.4, 1.6, 1.8, 2, 2.2, 2.5, 2.8, 3.2, 3.5, 4, 4.5, 5, 5.6, 6.3, 7.1, 8, 9, 10, 11, 13, 14, 16, 18, 20, 22, 25, 29, 32].map(n => 'f/' + n),
  0xd21e: ['Auto', ...[100, 125, 160, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000, 5000, 6400, 8000, 10000, 12800, 16000, 20000, 25600].map(String)],
  0x5010: Array.from({ length: 31 }, (_, i) => { const n = i - 15, v = Math.trunc(n / 3) + [0, 0.3, 0.7][Math.abs(n % 3)] * Math.sign(n); return n ? (n > 0 ? '+' : '-') + Math.abs(v).toFixed(1) : '0' }),
}

function Dial(canvas, turn) {
  const STEP = 78, BARS = 6, RADIUS = 1600, paint = canvas.getContext('2d')
  const still = matchMedia('(prefers-reduced-motion: reduce)')
  let labels, actual = 0, target = 0, at = 0, safe = [], running = false, drag = null, turned = 0

  function draw() {
    const ratio = devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight, middle = w / 2
    if (!w) return
    if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) Object.assign(canvas, { width: Math.round(w * ratio), height: Math.round(h * ratio) })
    paint.setTransform(ratio, 0, 0, ratio, 0, 0)
    paint.clearRect(0, 0, w, h)
    paint.textAlign = 'center'; paint.textBaseline = 'middle'; paint.lineCap = 'round'
    const reach = Math.ceil(middle / STEP) + 1
    for (let bar = Math.floor(at - reach) * BARS; bar <= Math.ceil(at + reach) * BARS; bar++) {
      const index = bar / BARS, offset = (index - at) * STEP, major = bar % BARS === 0
      if (labels && (index < 0 || index > labels.length - 1)) continue
      const a = offset / RADIUS, near = Math.exp(-((offset / 62) ** 2)), fade = Math.max(0, 1 - Math.abs(offset) / middle) ** 0.8
      paint.save()
      paint.translate(middle + RADIUS * Math.sin(a), 38 + RADIUS * (1 - Math.cos(a)))
      paint.rotate(a)
      const tall = (major ? 9 : 5) + near * 13
      paint.globalAlpha = fade * (major ? 0.62 + near * 0.38 : 0.26 + near * 0.6)
      paint.strokeStyle = '#fff'; paint.lineWidth = major ? 2.2 : 1.6
      if (near > 0.5) { paint.shadowColor = '#9db8ff'; paint.shadowBlur = 12 * near * ratio }
      paint.beginPath(); paint.moveTo(0, -tall); paint.lineTo(0, tall); paint.stroke()
      paint.shadowBlur = 0
      if (major && labels) {
        const close = Math.max(0, 1 - Math.abs(offset) / STEP), text = labels[index]
        paint.globalAlpha = fade * (0.6 + close * 0.4) * Math.max(0, Math.min(1, (h - 88 - RADIUS * (1 - Math.cos(a))) / 8))
        paint.fillStyle = '#fff'
        paint.font = `${close > 0.5 ? 600 : 500} ${12.5 + close * 11.5}px -apple-system, system-ui, sans-serif`
        paint.fillText(text, 0, 44)
        if (safe.includes(text)) { paint.fillStyle = '#9db8ff'; paint.beginPath(); paint.arc(0, 64, 2.2, 0, 7); paint.fill() }
      }
      // Where the camera still is while it catches up
      if (major && index === actual && actual !== target) { paint.globalAlpha = 1; paint.fillStyle = '#ffb454'; paint.beginPath(); paint.arc(0, -tall - 7, 2.6, 0, 7); paint.fill() }
      paint.restore()
    }
  }
  function run() {
    if (drag === null) at += (target - at) * 0.24
    if (Math.abs(target - at) < 0.004 && drag === null) at = target
    draw()
    running = at !== target || drag !== null
    if (running) requestAnimationFrame(run)
  }
  function go() {
    if (still.matches && drag === null) at = target
    if (!running) { running = true; requestAnimationFrame(run) }
  }

  canvas.onpointerdown = e => { canvas.setPointerCapture(e.pointerId); drag = { x: e.clientX, from: at, moved: false }; turned = target }
  canvas.onpointermove = e => {
    if (!drag) return
    const by = (drag.x - e.clientX) / STEP
    if (Math.abs(by) * STEP > 4) drag.moved = true
    if (!drag.moved) return
    at = labels ? Math.max(-0.4, Math.min(labels.length - 0.6, drag.from + by)) : drag.from + by
    const wanted = Math.round(at)
    if (wanted !== turned) { turn(wanted - turned); turned = wanted }
    go()
  }
  canvas.onpointerup = e => {
    if (drag && !drag.moved) turn(Math.round(at + (e.clientX - canvas.getBoundingClientRect().x - canvas.clientWidth / 2) / STEP) - target)
    drag = null; go()
  }
  canvas.onpointercancel = () => { drag = null; go() }
  new ResizeObserver(draw).observe(canvas)

  return {
    /** labels: the table or null; now: where the camera is; goal: where it is going; fresh: another setting */
    set(next, now, goal, marked, fresh) {
      const same = next === labels && now === actual && goal === target && marked.join() === safe.join()
      if (same && !fresh) return
      labels = next; actual = now; target = goal; safe = marked
      if (fresh) at = goal
      go()
    },
  }
}
