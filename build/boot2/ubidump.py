"""List and read UBI volumes of a slot in a raw chip image: volumes(img, slot) -> {name: (leb map, reserved, upd_marker)}"""
import sys, struct; sys.path.insert(0, '../emu'); import nandimg as N
def volumes(img, slot):
    d = N.read(img, N.SLOT[slot], N.SLOTSZ); L = {}; seqs = set()
    for p in range(0, len(d), 0x20000):
        if d[p:p+4] != b'UBI#': continue
        seqs.add(d[p+24:p+28]); v = d[p+2048:p+2048+64]
        if v[:4] != b'UBI!': continue
        vid, lnum = struct.unpack('>II', v[8:16]); sq = struct.unpack('>Q', v[40:48])[0]
        if (vid, lnum) not in L or L[vid, lnum][0] < sq: L[vid, lnum] = (sq, d[p+4096:p+0x20000])
    out = {}; t = [x for x in (L.get((0x7fffefff, 0)), L.get((0x7fffefff, 1))) if x and x[1][:4] != b'\xff' * 4 and x[1][171 * 128:171 * 128 + 4] != b'\xff' * 4]
    if not t: return out        # no complete copy of the volume table
    t = t[0]
    for i in range(128):
        r = t[1][172*i:172*i+172]; res, al, pad = struct.unpack('>III', r[:12]); ty, upd, nl = r[12], r[13], struct.unpack('>H', r[14:16])[0]
        if res: out[r[16:16+nl].decode()] = ({l: x[1] for (v, l), x in L.items() if v == i}, res, upd)
    return out
def data(v): m = v[0]; return b''.join(m.get(i, b'\xff' * 0x1f000) for i in range(max(m) + 1)) if m else b''
if __name__ == '__main__':
    for s in (0, 1):
        for n, v in volumes(sys.argv[1], s).items(): print(s, n, 'reserved', v[1], 'mapped', len(v[0]), 'upd_marker', v[2])
