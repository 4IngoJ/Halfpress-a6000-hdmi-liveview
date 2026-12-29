// node test_ready.js: the start page only warns about what is wrong
const assert = require('node:assert'), fs = require('node:fs')
const { checks } = new Function(fs.readFileSync(__dirname + '/ui/ready.js', 'utf8') + ';return { checks }')()
const good = { mode: 'M', battery: 97, shutter: '1/50', focusMode: 32772, light: 120, mains: 50 }, clean = { symbols: 'off', movie: 'photo' }
const ids = (change, fine = clean) => checks({ ...good, ...change }, fine).map(c => c.id).join()
assert.equal(ids({}), '')
assert.equal(ids({}, {}), 'movie,symbols'), assert.equal(ids({ mode: 'Movie A' }, {}), 'symbols'), assert.equal(ids({ mode: '' }, {}), 'symbols')
assert.equal(ids({ battery: 30 }), 'battery')
assert.equal(ids({ battery: -1 }), '')                      // the camera does not say
assert.equal(ids({ light: 20 }), 'light'), assert.equal(ids({ light: 240 }), 'light')
assert.equal(ids({ light: undefined, shutter: undefined, focusMode: undefined, battery: undefined }), '')
assert.equal(ids({ shutter: '1/200' }), 'shutter')
assert.equal(ids({ shutter: '1/60' }), 'shutter'), assert.equal(ids({ shutter: '1/60', mains: 60 }), '')
assert.equal(ids({ shutter: '1/8' }), 'slow'), assert.equal(ids({ shutter: '2"' }), 'slow'), assert.equal(ids({ shutter: '1/25' }), ''), assert.equal(ids({ shutter: '-' }), '')
assert.equal(ids({ shutter: '1/200' }, { ...clean, shutter: '1/200' }), '')         // waved through
assert.equal(ids({ shutter: '1/250' }, { ...clean, shutter: '1/200' }), 'shutter')  // but not for another speed
const auto = checks({ ...good, shutter: '1/30', auto: true }, clean)          // mode A: a button to change it would do nothing
assert(auto[0].id === 'shutter' && !auto[0].go)
assert.equal(ids({ shutter: '1/200', auto: true }, { ...clean, shutter: 'auto' }), '')    // hidden for every speed the camera picks
assert.equal(ids({ focusMode: 1, mode: 'M' }, { ...clean, focus: 'MF Movie' }), 'focus')     // kept for a call, but wrong for photos
assert.equal(ids({ focusMode: 1, mode: 'Movie M' }, { ...clean, focus: 'MF Movie' }), ''), assert.equal(ids({ focusMode: 1 }), 'focus'), assert.equal(ids({ focusMode: 1 }, { ...clean, focus: 'MF' }), '')
assert.equal(ids({ ratio: 1, mode: 'Movie A' }), ''), assert.equal(ids({ ratio: 1 }, { symbols: 'off' }), 'movie')      // Movie has no bars
assert(checks({ ...good, mode: 'Movie A', shutter: '1/200', auto: true }, clean)[0].text.includes('camera menu'))
assert.equal(ids({ ratio: 1 }), 'bars'), assert.equal(ids({ ratio: 2 }), ''), assert.equal(ids({ ratio: 1 }, { ...clean, bars: '3:2' }), '')
assert.equal(ids({ worked: 'ask' }), 'worked')
console.log('all cases OK')
