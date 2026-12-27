#!/usr/bin/env python3
"""Match each function of a rebuilt U-Boot ELF against the stock APPSBL code segment.
BL/BLX offsets, movw/movt immediates and relocated literal words are masked.
usage: uboot_func_compare.py <u-boot ELF> <stock code segment> <out.tsv> [tool prefix]"""
import sys, re, subprocess, struct, collections
elf, stock_p, out = sys.argv[1:4]
px = sys.argv[4] if len(sys.argv) > 4 else 'arm-openwrt-linux-'
stock = open(stock_p, 'rb').read()
BASE = 0x4a400000
def run(*a): return subprocess.run(a, capture_output=True, text=True, check=True).stdout
subprocess.run([px+'objcopy', '-O', 'binary', elf, out + '.img'], check=True)
img = open(out + '.img', 'rb').read()
rel = {int(l.split()[0], 16) for l in run(px+'readelf', '-rW', elf).splitlines() if 'R_ARM_RELATIVE' in l}
syms = {}
for l in run(px+'readelf', '-sW', elf).splitlines():
    p = l.split()
    if len(p) == 8 and p[3] == 'FUNC' and p[2] != '0':
        a = int(p[1], 16); syms.setdefault((a & ~1, int(p[2], 0), a & 1), p[7])
def pattern(b, addr, thumb):
    n = len(b); r = []; i = 0
    while i < n:
        if (addr + i) in rel and i + 4 <= n: r.append(b'[\\s\\S]{4}'); i += 4; continue
        if thumb and i + 4 <= n:
            h1, h2 = struct.unpack('<HH', b[i:i+4])
            if (h1 & 0xf800) == 0xf000 and (h2 & 0xc000) == 0xc000 or \
               (h1 & 0xf800) == 0xf000 and (h2 & 0xd000) == 0x9000 or \
               (h1 & 0xfb70) == 0xf240 and not h2 & 0x8000 and (h1 & 0x80 or True) and (h1 & 0xfbf0) in (0xf240, 0xf2c0):
                r.append(b'[\\s\\S]{4}'); i += 4; continue
            if (h1 & 0xe000) == 0xe000 and (h1 & 0x1800): r.append(re.escape(b[i:i+4])); i += 4; continue
            r.append(re.escape(b[i:i+2])); i += 2; continue
        if not thumb and i + 4 <= n and (b[i+3] & 0x0e) == 0x0a: r.append(b'[\\s\\S]{3}' + re.escape(b[i+3:i+4])); i += 4; continue
        r.append(re.escape(b[i:i+1])); i += 1
    return b''.join(r)
res = []; stat = collections.Counter()
for (a, sz, t), name in sorted(syms.items()):
    o = a - BASE
    if o < 0 or o + sz > len(img): continue
    m = [x.start() for x in re.finditer(b'(?=' + pattern(img[o:o+sz], a, t) + b')', stock) if x.start() % 2 == 0]
    k = 'match' if m else 'nomatch'
    stat[k] += 1; stat[k + '_bytes'] += sz
    res.append((name, a, sz, k, ','.join(hex(BASE + x) for x in m[:4])))
with open(out, 'w') as f:
    f.write('func\taddr\tsize\tresult\tstock_addr\n')
    for r in res: f.write('%s\t%#x\t%d\t%s\t%s\n' % r)
print(elf, dict(stat))
