#!/usr/bin/env python3
"""Side-by-side disassembly of the functions uboot_func_compare.py could not match.
usage: uboot_nomatch_disasm.py <cmp.tsv> <u-boot ELF> <stock code> <outdir> [tool prefix]"""
import sys, subprocess, os, re
tsv, elf, stock, outd = sys.argv[1:5]; px = sys.argv[5] if len(sys.argv) > 5 else 'arm-openwrt-linux-'
os.makedirs(outd, exist_ok=True)
rows = [l.rstrip('\n').split('\t') for l in open(tsv)][1:]
rows = [(r[0], int(r[1], 16), int(r[2]), r[3], [int(x, 16) for x in r[4].split(',') if x]) for r in rows]
# monotonic alignment
last = 0; place = []
for r in rows:
    c = [x for x in r[4] if x >= last and x - r[1] < 0x800 and x - r[1] > -0x800]
    place.append(c[0] if c else None)
    if c: last = c[0]
def dis(args): return subprocess.run([px+'objdump', '-d', '-M', 'force-thumb', *args], capture_output=True, text=True).stdout
names = {}
for r, p in zip(rows, place):
    if p: names[p] = r[0]
def norm(t):
    o = []
    for l in t.splitlines():
        m = re.match(r'\s*([0-9a-f]+):\s+((?:[0-9a-f]{4} ?)+)\s*(.*)', l)
        if m: o.append((int(m[1], 16), m[3]))
    return o
for i, (r, p) in enumerate(zip(rows, place)):
    if p: continue
    prev = next(((rows[j], place[j]) for j in range(i-1, -1, -1) if place[j]), None)
    nxt = next((place[j] for j in range(i+1, len(rows)) if place[j]), None)
    s = prev[1] + (r[1] - prev[0][1]) if rows[i-1] is prev[0] else prev[1] + prev[0][2]
    print(r[0], 'ours %#x +%d' % (r[1], r[2]), 'stock ~%#x..%s' % (s, hex(nxt) if nxt else '?'), 'prev', prev[0][0])
    a = dis(['--start-address=%#x' % r[1], '--stop-address=%#x' % (r[1]+r[2]), elf])
    b = dis(['-D', '-b', 'binary', '-marm', '--adjust-vma=0x4a400000', '--start-address=%#x' % s, '--stop-address=%#x' % nxt, stock])
    def sub(t):
        def f(m):
            v = int(m[1], 16); return '<' + names.get(v, m[1]) + '>'
        return '\n'.join(re.sub(r'\b(4a[0-9a-f]{6}|0x4a[0-9a-f]{6})\b(?!:)', lambda m: names.get(int(m[1], 16), m[1]), l) for l in t.splitlines())
    open(f'{outd}/{r[0]}.ours', 'w').write(a); open(f'{outd}/{r[0]}.stock', 'w').write(sub(b))
