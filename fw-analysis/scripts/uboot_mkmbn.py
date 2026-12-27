#!/usr/bin/env python3
"""Pack an IPQ9574 U-Boot ELF into the unsigned v6 MBN-in-ELF layout TP-Link flashes to 0:APPSBL.
usage: uboot_mkmbn.py <u-boot ELF> <out.mbn>
       uboot_mkmbn.py --check <APPSBL image>   verify the header, padding and hashes of an image
Layout: ELF header + 4 phdrs | 0x1000 hash segment (48-byte header + SHA-384 x4) | 0x12000 LOAD segment."""
import struct, sys, hashlib
H384 = lambda b: hashlib.sha384(b).digest()
def build(load, entry):
    va = (0x4a400000 + len(load) + 0xfff) & ~0xfff
    eh = struct.pack('<16sHHIIIIIHHHHHH', b'\x7fELF\x01\x01\x01' + bytes(9), 2, 40, 1, entry, 52, 0, 0x5000200, 52, 32, 4, 40, 0, 0)
    ph = struct.pack('<8I', 0, 0, 0, 0, 0xb4, 0, 0x7000000, 0)
    ph += struct.pack('<8I', 0, 0x1000, va, va, 0xf0, 0x1000, 0x2200000, 0x1000)
    ph += struct.pack('<8I', 1, 0x12000, 0x4a400000, 0x4a400000, len(load), len(load), 7, 0x10000)
    ph += struct.pack('<8I', 0x6474e551, 0x2000, 0, 0, 0, 0, 7, 0x10)
    hd = eh + ph
    hs = struct.pack('<12I', 0x15, 6, 0, 0, 0xc0, 0xc0, 0, 0, 0, 0, 0, 0)
    hs += H384(hd) + bytes(48) + H384(load) + bytes(48)
    return hd.ljust(0x1000, b'\0') + hs.ljust(0x11000, b'\0') + load
def load_seg(e):
    phoff = struct.unpack_from('<I', e, 28)[0]; n = struct.unpack_from('<H', e, 44)[0]
    s = [struct.unpack_from('<8I', e, phoff + 32*i) for i in range(n)]
    l = [p for p in s if p[0] == 1]; assert len(l) == 1 and l[0][2] == 0x4a400000 and l[0][4] == l[0][5]
    return e[l[0][1]:l[0][1] + l[0][4]], struct.unpack_from('<I', e, 24)[0]
def check(img):
    load, entry = load_seg(img); want = build(load, entry)
    d = [i for i in range(len(want)) if img[i] != want[i]]
    return len(want), d, img[len(want):].strip(b'\xff') == b''
if __name__ == '__main__':
    if sys.argv[1] == '--check':
        n, d, tail = check(open(sys.argv[2], 'rb').read())
        print('image bytes', n, 'differs from canonical packing at', [hex(x) for x in d[:16]], 'rest is 0xff:', tail); sys.exit(bool(d))
    load, entry = load_seg(open(sys.argv[1], 'rb').read()); out = build(load, entry)
    open(sys.argv[2], 'wb').write(out); print(sys.argv[2], len(out), hashlib.sha256(out).hexdigest())
