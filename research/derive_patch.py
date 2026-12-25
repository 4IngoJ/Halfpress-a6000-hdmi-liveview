"""Shows how the two patch bytes were found in the compressed image. Writes a local file only.
Usage: derive_patch.py <nflasha15 from your backup> <output>"""
import struct, sys

FS = 0x43e7920 + 0xe                     # position in the unpacked ext2 image
CTX = bytes.fromhex('b0b500af0446fff7cbff98b1237a73b9fff7baff')
NEW = {FS: 0x0e, FS + 1: 0xe0}           # cbnz r3 -> b (same target)
LEN = list(range(3, 17)) + [32, 64]

def inflate(b, p):
    """-> (plain data, end, {plain position: position of the literal in the image})"""
    out, lit, t = bytearray(), {}, b[p]
    if t == 0x0f:
        n = b[p+2] | b[p+3] << 8
        return b[p+4:p+4+n], p+4+n, {i: p+4+i for i in range(n)}
    assert t == 0xf0, hex(t)
    p += 1
    while True:
        f = b[p]; p += 1
        for i in range(8):
            if f >> i & 1:
                l, bd = LEN[b[p] >> 4], (b[p] & 15) << 8 | b[p+1]; p += 2
                if not bd: return bytes(out), p, lit
                for _ in range(l): out.append(out[-bd])
            else:
                lit[len(out)] = p; out.append(b[p]); p += 1

def block(b, k):
    o, n = struct.unpack_from('<II', b, struct.unpack_from('<I', b, 8)[0] + 8*k)
    p, out, lit = o, b'', {}
    while len(out) < 0x10000:
        d, e, m = inflate(b, p)
        lit.update({len(out)+i: q for i, q in m.items()}); out += d
        p = e
        while len(out) < 0x10000 and b[p] not in (0x0f, 0xf0): p += 1   # alignment
    assert p <= o + n
    return out, lit

def main():
    b = bytearray(open(sys.argv[1], 'rb').read()); assert b[:4] == b'TPZL'
    k = FS >> 16; base = k << 16
    old, lit = block(b, k)
    assert old[FS-0xe-base:][:len(CTX)] == CTX, 'other firmware or already patched'
    want = bytearray(old)
    for a, v in NEW.items():
        want[a-base] = v; b[lit[a-base]] = v      # KeyError: byte is not a literal
    new, _ = block(b, k)
    diff = [i for i in range(len(old)) if old[i] != new[i]]
    assert new == bytes(want), 'side effects: %s' % [hex(base+i) for i in diff]
    open(sys.argv[2], 'wb').write(b)
    print('ok, changed bytes in the image:', [hex(lit[a-base]) for a in NEW])
if __name__ == '__main__': main()
