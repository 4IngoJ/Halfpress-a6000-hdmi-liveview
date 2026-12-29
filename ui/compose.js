// Grade, frame, text. One function draws both the preview and the finished picture.
const FORMATS = [['orig', 'Original'], ['1:1', '1:1'], ['4:5', '4:5'], ['9:16', '9:16'], ['16:9', '16:9']]
const FONTS = { Lexend: ['Lexend, system-ui, sans-serif', 600], Sans: ['-apple-system, system-ui, sans-serif', 700], Serif: ['"New York", ui-serif, Georgia, serif', 600], Didone: ['Didot, "Bodoni 72", serif', 400],
  Condensed: ['"Avenir Next Condensed", "Arial Narrow", sans-serif', 700], Rounded: ['ui-rounded, "SF Pro Rounded", system-ui, sans-serif', 700], Mono: ['ui-monospace, Menlo, monospace', 500] }
const ADJUST = [['light', 'Light', -100, 100], ['contrast', 'Contrast', -100, 100], ['colour', 'Colour', -100, 100], ['warmth', 'Warmth', -100, 100], ['vignette', 'Vignette', 0, 100], ['grain', 'Grain', 0, 100]]
const PLAIN = { format: 'orig', fit: 'fill', frame: 'none', width: 5, paper: '#ffffff', lut: '', strength: 100, light: 0, contrast: 0, colour: 0, warmth: 0, vignette: 0, grain: 0, texts: [] }

// ---- LUTs: a few of our own, and any .cube file
const grey = (r, g, b) => r * 0.2126 + g * 0.7152 + b * 0.0722
const curve = (v, k) => v + k * (v - 0.5) * v * (1 - v) * 4          // k > 0 steepens the middle
const OWN = {
  'Soft warm': (r, g, b) => [0.03 + r * 0.98, 0.025 + g * 0.945, 0.03 + b * 0.86].map(v => curve(v, -0.12)),
  'Film': (r, g, b) => { const l = grey(r, g, b); return [curve(r, 0.35) + 0.05 * l - 0.012, curve(g, 0.3) + 0.012, curve(b, 0.18) * 0.93 + 0.045 * (1 - l)].map(v => 0.02 + v * 0.96) },
  'Cool': (r, g, b) => { const l = grey(r, g, b); return [l + (r - l) * 0.85 - 0.02, l + (g - l) * 0.9 + 0.005, l + (b - l) * 0.95 + 0.045].map(v => curve(v, 0.22)) },
  'Faded': (r, g, b) => { const l = grey(r, g, b); return [l + (r - l) * 0.72, l + (g - l) * 0.72, l + (b - l) * 0.68].map((v, i) => [0.1, 0.095, 0.105][i] + v * 0.82) },
  'Evening': (r, g, b) => { const l = grey(r, g, b); return [curve(r, 0.3) * 1.04, curve(g, 0.25) * 0.94, curve(b, 0.1) * 0.8 + 0.09 * (1 - l) ** 2] },
  'Black and white': (r, g, b) => Array(3).fill(curve(r * 0.35 + g * 0.55 + b * 0.1, 0.15)),
  'Hard black and white': (r, g, b) => Array(3).fill(curve(curve(r * 0.45 + g * 0.5 + b * 0.05, 0.9), 0.5)),
}
function bake(change, size = 33) {
  const data = new Float32Array(size ** 3 * 4)
  for (let i = 0, b = 0; b < size; b++) for (let g = 0; g < size; g++) for (let r = 0; r < size; r++, i += 4) {
    const out = change(r / (size - 1), g / (size - 1), b / (size - 1))
    for (let c = 0; c < 3; c++) data[i + c] = Math.max(0, Math.min(1, out[c]))
    data[i + 3] = 1
  }
  return { size, data, low: [0, 0, 0], high: [1, 1, 1] }
}
function parseCube(text) {
  let size = 0, flat = false, low = [0, 0, 0], high = [1, 1, 1]
  const rows = []
  for (const line of text.split(/\r?\n/)) {
    const [word, ...rest] = line.trim().split(/\s+/)
    if (!word || word[0] === '#') continue
    if (word === 'LUT_3D_SIZE' || word === 'LUT_1D_SIZE') { size = +rest[0]; flat = word[4] === '1' }
    else if (word === 'DOMAIN_MIN') low = rest.map(Number)
    else if (word === 'DOMAIN_MAX') high = rest.map(Number)
    else if (/^[-+.\d]/.test(word)) rows.push([+word, +rest[0], +rest[1]])
  }
  const wanted = flat ? size : size ** 3
  if (!(size >= 2 && size <= (flat ? 65536 : 129)) || rows.length !== wanted || rows.some(r => r.some(v => !Number.isFinite(v)))) throw new Error('This LUT is damaged or incomplete.')
  if (flat) {
    const at = (v, c) => { const p = v * (size - 1), i = Math.min(size - 2, Math.floor(p)); return rows[i][c] + (rows[i + 1][c] - rows[i][c]) * (p - i) }
    return { ...bake((r, g, b) => [at(r, 0), at(g, 1), at(b, 2)]), low, high }
  }
  const data = new Float32Array(wanted * 4)
  rows.forEach((r, i) => data.set([...r, 1], i * 4))
  return { size, data, low, high }
}

// ---- grading on the graphics chip
function Grader() {
  const canvas = document.createElement('canvas'), gl = canvas.getContext('webgl2', { preserveDrawingBuffer: true, premultipliedAlpha: false })
  if (!gl) return null
  const shader = (type, source) => { const s = gl.createShader(type); gl.shaderSource(s, source); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s }
  const program = gl.createProgram()
  gl.attachShader(program, shader(gl.VERTEX_SHADER, `#version 300 es
    uniform vec4 crop; out vec2 at, spot;
    void main() { spot = vec2(gl_VertexID & 1, gl_VertexID >> 1); at = crop.xy + vec2(spot.x, 1. - spot.y) * crop.zw; gl_Position = vec4(spot * 2. - 1., 0, 1); }`))
  gl.attachShader(program, shader(gl.FRAGMENT_SHADER, `#version 300 es
    precision highp float; precision highp sampler3D;
    uniform sampler2D photo; uniform sampler3D lut; uniform float size, strength, light, contrast, colour, warmth, vignette, grain, aspect, seed;
    uniform vec3 low, high; in vec2 at, spot; out vec4 result;
    float noise(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
    void main() {
      vec3 c = pow(texture(photo, at).rgb, vec3(2.2)) * exp2(light * 1.6);
      c *= vec3(1. + warmth * .22, 1. + warmth * .02, 1. - warmth * .24);
      c = pow(max(c, 0.), vec3(1. / 2.2));
      c = min(c, 1. - .12 * exp(-max(c - .88, 0.) / .12) * step(.88, c));            // rolls highlights off instead of clipping
      c = c + contrast * (c - .5) * c * (1. - c) * 3.2 * step(0., 1. - c);
      float l = dot(c, vec3(.2126, .7152, .0722));
      c = clamp(mix(vec3(l), c, 1. + colour), 0., 1.);
      vec3 cell = clamp((c - low) / (high - low), 0., 1.) * (size - 1.) / size + .5 / size;
      c = mix(c, texture(lut, cell).rgb, strength);
      vec2 v = (spot - .5) * vec2(aspect, 1.) / length(vec2(aspect, 1.)) * 2.;
      c *= 1. - vignette * smoothstep(.35, 1.05, length(v)) * .8;
      vec2 g = spot * vec2(aspect, 1.) * 900.;
      c += (noise(floor(g) + seed) + noise(floor(g * .5) + 7.) - 1.) * grain * .16 * (1. - .5 * l);
      result = vec4(clamp(c, 0., 1.), 1);
    }`))
  gl.linkProgram(program); gl.useProgram(program)
  const at = name => gl.getUniformLocation(program, name), most = gl.getParameter(gl.MAX_TEXTURE_SIZE)
  gl.uniform1i(at('photo'), 0); gl.uniform1i(at('lut'), 1)
  const photo = gl.createTexture(), cube = gl.createTexture()
  let loaded = null, table = null
  const none = bake((r, g, b) => [r, g, b], 2)
  return {
    canvas, most,
    /** source: a bitmap or canvas; crop: x, y, width, height of it, 0 to 1 */
    draw(source, crop, w, h, edit, lut) {
      if (source !== loaded) {
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, photo)
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source); gl.generateMipmap(gl.TEXTURE_2D)
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR)
        for (const side of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, side, gl.CLAMP_TO_EDGE)
        loaded = source
      }
      lut ||= none
      if (lut !== table) {
        gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_3D, cube)
        gl.texImage3D(gl.TEXTURE_3D, 0, gl.RGBA16F, lut.size, lut.size, lut.size, 0, gl.RGBA, gl.FLOAT, lut.data)
        for (const filter of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_3D, filter, gl.LINEAR)
        for (const side of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T, gl.TEXTURE_WRAP_R]) gl.texParameteri(gl.TEXTURE_3D, side, gl.CLAMP_TO_EDGE)
        table = lut
      }
      if (canvas.width !== w || canvas.height !== h) Object.assign(canvas, { width: w, height: h })
      gl.viewport(0, 0, w, h)
      gl.uniform4f(at('crop'), ...crop); gl.uniform1f(at('size'), lut.size); gl.uniform3f(at('low'), ...lut.low); gl.uniform3f(at('high'), ...lut.high)
      for (const name of ['light', 'contrast', 'colour', 'warmth', 'vignette', 'grain']) gl.uniform1f(at(name), edit[name] / 100)
      gl.uniform1f(at('strength'), lut === none ? 0 : edit.strength / 100); gl.uniform1f(at('aspect'), w / h); gl.uniform1f(at('seed'), 3)
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)
      return canvas
    },
  }
}

// ---- layout: where the photo sits on the paper, in units of the finished width and height
function layout(edit, aspect) {
  const ratio = edit.format === 'orig' ? null : edit.format.split(':').reduce((a, b) => a / b)
  const share = edit.frame === 'none' ? 0 : edit.width / 100, foot = edit.frame === 'instant' ? 3.4 : 1
  let W, H, b
  if (ratio) { W = ratio; H = 1; b = share * Math.min(W, H) } else { b = share * Math.min(aspect, 1); W = aspect + 2 * b; H = 1 + b + b * foot }
  let x = b, y = b, w = W - 2 * b, h = Math.max(0.05, H - b - b * foot)
  let cw = 1, ch = 1
  if (ratio && edit.fit === 'fit') {
    const wide = aspect > w / h, pw = wide ? w : h * aspect, ph = wide ? w / aspect : h
    x += (w - pw) / 2; y += (h - ph) / 2; w = pw; h = ph
  } else if (aspect > w / h) cw = w / h / aspect; else ch = aspect / (w / h)
  const zoom = edit.zoom || 1; cw /= zoom; ch /= zoom
  return { ratio: W / H, x: x / W, y: y / H, w: w / W, h: h / H, crop: [(1 - cw) * (edit.panX ?? 0.5), (1 - ch) * (edit.panY ?? 0.5), cw, ch] }
}
function wrap(paint, text, most) {
  const lines = []
  for (const part of text.split('\n')) {
    let line = ''
    for (const word of part.split(' ')) {
      if (line && paint.measureText(line + ' ' + word).width > most) { lines.push(line); line = word } else line = line ? line + ' ' + word : word
    }
    lines.push(line)
  }
  return lines
}
function compose(grader, canvas, source, edit, lut, W, plan = layout(edit, source.width / source.height)) {
  const H = Math.round(W / plan.ratio), paint = canvas.getContext('2d')
  if (canvas.width !== W || canvas.height !== H) Object.assign(canvas, { width: W, height: H })
  paint.fillStyle = edit.paper; paint.fillRect(0, 0, W, H)
  const x = Math.round(plan.x * W), y = Math.round(plan.y * H), w = Math.max(1, Math.round(plan.w * W)), h = Math.max(1, Math.round(plan.h * H))
  paint.drawImage(grader.draw(source, plan.crop, w, h, edit, lut), x, y)
  for (const t of edit.texts) {
    const size = t.size / 100 * W, [family, weight] = FONTS[t.font] || FONTS.Sans
    paint.font = `${weight} ${size}px ${family}`; paint.textAlign = t.align; paint.textBaseline = 'middle'
    if ('letterSpacing' in paint) paint.letterSpacing = (t.font === 'Mono' ? 0 : -0.015 * size) + 'px'
    const lines = wrap(paint, t.text || ' ', W * 0.9), step = size * 1.16, wide = Math.max(size, ...lines.map(l => paint.measureText(l).width)), tall = lines.length * step
    const left = t.x * W - (t.align === 'center' ? wide / 2 : t.align === 'right' ? wide : 0), top = t.y * H - tall / 2, pad = size * 0.32
    if (t.plate) { paint.fillStyle = grey(...[1, 3, 5].map(i => parseInt(t.ink.slice(i, i + 2), 16) / 255)) > 0.5 ? '#000' : '#fff'; paint.beginPath(); paint.roundRect(left - pad, top - pad * 0.7, wide + 2 * pad, tall + pad * 1.4, size * 0.22); paint.fill() }
    paint.fillStyle = t.ink
    lines.forEach((line, i) => paint.fillText(line, t.x * W, top + step * (i + 0.5)))
    t.box = [(left - pad) / W, (top - pad * 0.7) / H, (wide + 2 * pad) / W, (tall + pad * 1.4) / H]
  }
  if ('letterSpacing' in paint) paint.letterSpacing = '0px'
}
if (typeof module !== 'undefined') module.exports = { parseCube, layout, PLAIN, bake, OWN }
