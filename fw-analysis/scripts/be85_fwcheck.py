#!/usr/bin/env python3
"""Check a BE85 firmware file the way the stock U-Boot recovery page does (nm_upgradeFirmware).
usage: be85_fwcheck.py <firmware.bin> <nm_fwup.c with l_rsaPubKey> [mtd15 dump to compare the rootfs with]"""
import sys, re, base64, struct, hashlib
fw = open(sys.argv[1], 'rb').read(); src = open(sys.argv[2], encoding='latin-1').read()
k = re.search(r'l_rsaPubKey\[\] = (.*?);', src, re.S)[1]; blob = base64.b64decode(''.join(re.findall(r'"([^"]*)"', k)))
bits, e = struct.unpack_from('<II', blob, 12); n = int.from_bytes(blob[20:20 + bits // 8], 'little')
size = struct.unpack('>I', fw[:4])[0]; print('file', len(fw), 'header size', size, 'key', bits, 'bit, e', e)
S = 0x14 + 0x11c; sig = fw[S:S + 0x80]; h = hashlib.md5(fw[0x14:S] + bytes(0x80) + fw[S + 0x80:]).digest()
pre = bytes.fromhex('3021300906052b0e03021a05000414')  # SHA-1 DigestInfo; U-Boot hashes the MD5 once more
want = b'\0\1' + b'\xff' * (bits // 8 - 3 - len(pre) - 20) + b'\0' + pre + hashlib.sha1(h).digest()
print('signature valid:', pow(int.from_bytes(sig, 'little'), e, n).to_bytes(bits // 8, 'big') == want)
print('size limits ok:', 0x1014 + 0x800 <= size <= 0x1014 + 0x800 + 0x3000000 and size <= len(fw))
b = fw[0x1014:]; root, num, manu = struct.unpack('>III', b[:12]); print('rootfs bytes', root, 'partitions', num, 'isManu', manu)
off = root; ok = True
for i in range(num):
    name, base, sz, ct = struct.unpack_from('>32sIII', b, 12 + 44 * i); name = name.split(b'\0')[0].decode(); ok &= base == off; off += sz
    d = b[0x800 + base:0x800 + base + sz]; print(' ', name, sz, d.decode(errors='replace').strip()[:900] if name in ('support-list', 'soft-version') else '')
print('table consistent:', ok and off + 0x800 <= len(b)); r = b[0x800:0x800 + root]; print('rootfs magic', r[:4])
if len(sys.argv) > 3:
    m = open(sys.argv[3], 'rb').read(); P = 0x20000
    def vol(x):
        o = {}
        for i in range(0, len(x) - P + 1, P):
            if x[i:i+4] == b'UBI#' and x[i+2048:i+2052] == b'UBI!':
                v, l = struct.unpack_from('>II', x, i + 2048 + 8)
                if v < 128: o[(v, l)] = x[i+4096:i+P]
        return o
    A, B = vol(r), vol(m); print('UBI data blocks in file', len(A), 'in unit', len(B), 'identical', sum(1 for q in A if B.get(q) == A[q]))
