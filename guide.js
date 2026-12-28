// The connection guide shown while no camera is found: an A6000 in the dark, drawn with a few lines of
// WebGL (no 3D library, no model file). Units are centimetres. Front (lens) is +z, the photographer's
// left, where the ports are, is +x.
(() => {
const SHADER = `
precision highp float;
uniform vec2 res;
uniform vec3 eye, fw, rt, up;
uniform float focal, gap;                       // gap: how far the USB plug is from its port

float box(vec3 p, vec3 b, float r) { vec3 q = abs(p) - b + r; return length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.) - r; }
float cyl(vec3 p, float r, float h, float e) { vec2 d = vec2(length(p.xy) - r, abs(p.z) - h) + e; return min(max(d.x, d.y), 0.) + length(max(d, 0.)) - e; }
float seg(vec3 p, vec3 a, vec3 b, float r) { vec3 pa = p - a, ba = b - a; return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0., 1.)) - r; }
vec2 add(vec2 a, float d, float m) { return d < a.x ? vec2(d, m) : a; }

// plug: metal tip, housing and cable; k is the distance from the port
vec2 plug(vec2 s, vec3 p, float y, float k, float material, float drop) {
  vec3 q = p - vec3(k, y, -.15);
  s = add(s, box(q - vec3(5.95, 0., 0.), vec3(.4, .2, .46), .06), 3.);
  s = add(s, box(q - vec3(6.95, 0., 0.), vec3(.65, .4, .72), .22), 9.);
  s = add(s, box(q - vec3(6.4, 0., 0.), vec3(.07, .42, .74), .05), material);
  float cable = min(seg(q, vec3(7.5, 0., 0.), vec3(8.8, -.3, .2), .2), seg(q, vec3(8.8, -.3, .2), vec3(9.6, -1.6, .4), .2));
  return add(s, min(cable, seg(q, vec3(9.6, -1.6, .4), vec3(9.7, -drop, .4), .2)), 9.);
}

vec2 map(vec3 p) {
  float body = box(p, vec3(6., 3.25, 1.6), .5);
  body = max(body, -box(p - vec3(6., -.1, -.15), vec3(.45, 2.05, 1.), .3));     // the port bay
  vec2 s = vec2(body, 1.);
  s = add(s, box(p - vec3(5.55, -.1, -.15), vec3(.05, 1.95, .92), .04), 8.);

  vec3 u = p - vec3(5.68, .7, -.15);                                            // micro USB
  s = add(s, max(box(u, vec3(.16, .34, .66), .12), -box(u, vec3(.4, .2, .5), .08)), 6.);
  vec3 h = p - vec3(5.68, -.95, -.15);                                          // micro HDMI
  s = add(s, max(box(h, vec3(.16, .38, .6), .06), -box(h, vec3(.4, .24, .46), .04)), 7.);
  s = add(s, box(p - vec3(5.62, 1.7, -.15), vec3(.05, .1, .1), .05), 10.);      // charge lamp

  vec3 f = p - vec3(6., -.1, -1.25);                                            // open flap
  float along = dot(f.xz, vec2(.5, -.87)), across = dot(f.xz, vec2(.87, .5));
  s = add(s, box(vec3(along - .85, f.y, across), vec3(.85, 2., .09), .08), 1.);

  s = add(s, box(p - vec3(4.15, 2.75, -1.75), vec3(1.3, .8, .55), .35), 1.);    // viewfinder
  s = add(s, box(p - vec3(4.15, 2.75, -2.3), vec3(.95, .55, .12), .1), 4.);
  s = add(s, box(p - vec3(.8, 3.3, -.1), vec3(1.9, .3, 1.25), .14), 1.);        // flash
  s = add(s, box(p - vec3(.8, 3.66, -.5), vec3(.95, .06, .85), .03), 3.);       // hot shoe
  s = add(s, box(p - vec3(-4.75, -.05, 1.5), vec3(1.25, 3.2, 1.15), 1.), 2.);   // grip
  s = add(s, cyl((p - vec3(-4.85, 3.4, 1.55)).xzy, .55, .2, .1), 3.);           // shutter button
  vec3 d = p - vec3(-4.2, 3.45, -.45);
  s = add(s, cyl(d.xzy, .95 + .025 * sin(atan(d.z, d.x) * 48.), .36, .08), 3.);  // mode dial
  s = add(s, cyl((p - vec3(-2.2, 3.3, -.6)).xzy, .72, .22, .07), 3.);

  vec3 l = p - vec3(1.1, -.3, 0.);                                              // lens
  s = add(s, cyl(l - vec3(0., 0., 1.75), 3., .2, .06), 3.);
  float tube = cyl(l - vec3(0., 0., 2.8), 2.75, 1.05, .15);
  float knurl = cyl(l - vec3(0., 0., 3.55), 2.86 + .03 * sin(atan(l.y, l.x) * 90.), .45, .08);
  float hole = -cyl(l - vec3(0., 0., 4.2), 2., .7, .05);
  s = add(s, max(tube, hole), 1.);
  s = add(s, max(knurl, hole), 5.);
  s = add(s, max(length(l - vec3(0., 0., 1.)) - 3., length(l.xy) - 1.95), 4.);

  s = plug(s, p, .7, gap, 6., 7.);
  return plug(s, p, -.95, 1.7, 7., 5.5);
}

vec3 normal(vec3 p) {
  vec2 e = vec2(.004, -.004);
  return normalize(e.xyy * map(p + e.xyy).x + e.yyx * map(p + e.yyx).x + e.yxy * map(p + e.yxy).x + e.xxx * map(p + e.xxx).x);
}

// what the surfaces reflect: a strip light above and one behind
vec3 room(vec3 r) {
  return vec3(.55, .58, .62) * smoothstep(.75, .98, r.y) + vec3(.5) * smoothstep(.9, 1., dot(r, normalize(vec3(.55, .25, -.8))))
       + vec3(.12) * smoothstep(.8, 1., dot(r, normalize(vec3(1., .1, .5))));
}

void main() {
  vec2 uv = (2. * gl_FragCoord.xy - res) / res.y;
  vec3 rd = normalize(fw * focal + rt * uv.x + up * uv.y);
  vec3 oc = eye - vec3(2., 0., .5);
  float b = dot(oc, rd), c = dot(oc, oc) - 190., t = -b - sqrt(max(b * b - c, 0.));
  vec3 color = vec3(0.);
  vec2 s = vec2(1.);
  if (b * b > c) for (int i = 0; i < 120; i++) {
    s = map(eye + rd * t);
    if (s.x < .003 || t > 80.) break;
    t += s.x * .9;
  }
  if (s.x < .01) {
    vec3 p = eye + rd * t, n = normal(p), v = -rd;
    float m = s.y;
    if (m == 2.) n = normalize(n + .16 * sin(p.zxy * 31. + sin(p.yzx * 17.) * 2.));   // leather
    float albedo = m == 3. ? .05 : m == 4. ? .002 : m == 8. ? .012 : m == 9. ? .03 : .016;
    float gloss = m == 3. ? 1.1 : m == 4. ? 1.6 : m == 2. ? .25 : .55;
    vec3 key = normalize(vec3(.75, .8, .45)), back = normalize(vec3(-.35, .75, -.6)), side = normalize(vec3(.6, .15, -.8));
    float open = clamp(map(p + n * .5).x / .5, .25, 1.);
    float fresnel = pow(1. - max(dot(n, v), 0.), 3.);
    color = vec3(albedo * (.55 * max(dot(n, key), 0.) + .12 * max(dot(n, v), 0.) + .05));
    color += gloss * .09 * pow(max(dot(n, normalize(key + v)), 0.), 30.);
    color += fresnel * gloss * (1.1 * max(dot(n, back), 0.) + .75 * max(dot(n, side), 0.)) * vec3(.75, .82, .9);
    color += room(reflect(rd, n)) * gloss * (.025 + .6 * fresnel);
    color *= open;
    if (m == 6.) color += vec3(.1, .75, .62);
    if (m == 7.) color += vec3(.72, .5, .2);
    if (m == 10.) color += vec3(.5, .2, .02);
    if (m == 8. || m == 1.) color += vec3(.02, .11, .09) * exp(-1.6 * length(p - vec3(5.6, .7, -.15)))
                                  + vec3(.1, .07, .03) * exp(-1.6 * length(p - vec3(5.6, -.95, -.15)));
  }
  gl_FragColor = vec4(pow(color, vec3(.4545)), 1.);
}`

const $ = id => document.getElementById(id)
const guide = $('guide'), canvas = guide.querySelector('canvas'), lines = guide.querySelector('path')
const gl = canvas.getContext('webgl')
let program, yaw = 1.02, pitch = .3, plugged = false, dismissed = false, queued = false

function setup() {
  program = gl.createProgram()
  for (const [type, source] of [[gl.VERTEX_SHADER, 'attribute vec2 a; void main() { gl_Position = vec4(a, 0., 1.); }'],
                                [gl.FRAGMENT_SHADER, SHADER]]) {
    const shader = gl.createShader(type)
    gl.shaderSource(shader, source); gl.compileShader(shader)
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return console.warn(gl.getShaderInfoLog(shader)), program = null
    gl.attachShader(program, shader)
  }
  gl.linkProgram(program); gl.useProgram(program)
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0)
}

const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
const unit = a => a.map(x => x / Math.hypot(...a))
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

function draw() {
  queued = false
  const width = canvas.clientWidth, height = canvas.clientHeight
  if (guide.hidden || !width || !height) return
  const focal = 3.2, target = [3.6, -.4, 0]
  const distance = focal * 8.2 / Math.min(1, width / height * .78)
  const away = [Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)]
  const fw = away.map(x => -x), rt = unit(cross(fw, [0, 1, 0])), up = cross(rt, fw)
  const aside = width > 640 ? 2.8 : 0, down = width > 640 ? 0 : 4       // make room for the steps
  const eye = target.map((x, i) => x - rt[i] * aside + up[i] * down + away[i] * distance)
  if (program) {
    const scale = Math.min(devicePixelRatio, 2)
    canvas.width = width * scale; canvas.height = height * scale
    gl.viewport(0, 0, canvas.width, canvas.height)
    const at = name => gl.getUniformLocation(program, name)
    gl.uniform2f(at('res'), canvas.width, canvas.height)
    for (const [name, value] of Object.entries({ eye, fw, rt, up })) gl.uniform3fv(at(name), value)
    gl.uniform1f(at('focal'), focal)
    gl.uniform1f(at('gap'), plugged ? 0 : 1.7)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
  // the two labels follow their ports; they are hidden when that side faces away
  const visible = program && away[0] > .2
  const path = [['tagUsb', [5.7, .7, -.15], -150], ['tagHdmi', [5.7, -.95, -.15], 130]].map(([id, point, rise]) => {
    const tag = $(id), d = point.map((x, i) => x - eye[i]), z = dot(d, fw)
    const x = width / 2 + dot(d, rt) / z * focal * height / 2, y = height / 2 - dot(d, up) / z * focal * height / 2
    tag.hidden = !visible
    if (!visible) return ''
    const left = Math.max(8, Math.min(width - tag.offsetWidth - 16, x + 30))
    const top = Math.max(8, Math.min(height - tag.offsetHeight - 16, y + rise))
    tag.style.transform = `translate(${left}px, ${top}px)`
    return `M${x} ${y}L${left + 14} ${rise < 0 ? top + tag.offsetHeight : top}`
  }).join('')
  lines.setAttribute('d', path)
}
const redraw = () => { if (!queued) { queued = true; requestAnimationFrame(draw) } }

const turn = (x, y) => { yaw += x; pitch = Math.max(-.2, Math.min(1.1, pitch + y)); redraw() }
canvas.onpointerdown = e => canvas.setPointerCapture(e.pointerId)
canvas.onpointermove = e => { if (canvas.hasPointerCapture(e.pointerId)) turn(-e.movementX * .008, e.movementY * .006) }
canvas.onkeydown = e => {
  const step = { ArrowLeft: [-.15, 0], ArrowRight: [.15, 0], ArrowUp: [0, .1], ArrowDown: [0, -.1] }[e.key]
  if (step) { e.preventDefault(); turn(...step) }
}
new ResizeObserver(redraw).observe(guide)
$('hideGuide').onclick = () => { dismissed = true; guide.hidden = true; $('help').hidden = false }
$('help').onclick = () => { dismissed = false; guide.hidden = false; $('help').hidden = true; redraw() }
if (gl) {
  setup()
  canvas.addEventListener('webglcontextlost', e => e.preventDefault())
  canvas.addEventListener('webglcontextrestored', () => { setup(); redraw() })
}

window.guide = {
  update(state) {
    const message = state.message || ''
    const wrongMode = message.startsWith('The camera is in the wrong USB mode')
    const missing = !state.connected && (wrongMode || message.startsWith('No camera found') || message.startsWith('Connection lost'))
    if (state.connected) dismissed = false
    $('help').hidden = !(missing && dismissed)
    const was = [guide.hidden, plugged].join()
    guide.hidden = !missing || dismissed
    plugged = wrongMode
    $('guideTitle').textContent = wrongMode ? 'Wrong USB mode' : 'Connect your A6000'
    $('stepUsb').classList.toggle('done', wrongMode)
    $('stepMode').classList.toggle('now', wrongMode)
    if (was !== [guide.hidden, plugged].join()) redraw()
  },
}
})()
