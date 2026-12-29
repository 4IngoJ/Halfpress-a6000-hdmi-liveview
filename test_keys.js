// node test_keys.js: no key may ever do two things
const assert = require('node:assert'), fs = require('node:fs')
const { assign, keyFor, keyOf, ACTIONS } = new Function('addEventListener', fs.readFileSync(__dirname + '/ui/keys.js', 'utf8') + ';return { assign, keyFor, keyOf, ACTIONS }')(() => {})
const all = own => Object.keys(ACTIONS).map(id => keyFor(id, own)), unique = own => new Set(all(own)).size === all(own).length
assert(unique({}))
let own = assign({}, 'record', 'M')
assert.deepEqual(own, { record: 'M' })
own = assign(own, 'photo', 'G')                             // taken by the grid, which gets the space bar
assert.deepEqual(own, { record: 'M', photo: 'G', grid: 'Space' })
assert(unique(own))
assert.deepEqual(assign(own, 'photo', 'Space'), { record: 'M' })       // back again
assert.deepEqual(assign({ gone: 'Q' }, 'grid', 'G'), {})    // same key, and an action that no longer exists
for (let i = 0, keys = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', ids = Object.keys(ACTIONS); i < 2000; i++) {
  own = assign(own, ids[i * 7 % ids.length], keys[i * 11 % keys.length])
  assert(unique(own))
}
assert.equal(keyOf({ key: 'z', code: 'KeyY' }), 'Z')        // a German keyboard
assert.equal(keyOf({ key: '&', code: 'Digit1' }), '1')      // a French one
assert.equal(keyOf({ key: ' ', code: 'Space' }), 'Space')
console.log('all cases OK')
