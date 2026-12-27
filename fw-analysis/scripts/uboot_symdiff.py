#!/usr/bin/env python3
"""Compare two U-Boot ELFs per function by symbolic disassembly (addresses replaced by symbol names).
usage: uboot_symdiff.py <old ELF> <new ELF> <tool prefix>"""
import sys, re, subprocess, collections
px = sys.argv[3]
def load(e):
    syms = {}
    for l in subprocess.run([px+'nm', '-n', e], capture_output=True, text=True).stdout.splitlines():
        a, t, n = l.split()[:3] if len(l.split()) == 3 else ('0', 'x', '')
        if n and not n.startswith('$'): syms.setdefault(int(a, 16) & ~1, n)
    ro = subprocess.run([px+'objcopy', '-O', 'binary', e, '/dev/stdout'], capture_output=True).stdout
    def lit(v):
        o = v - 0x4a400000
        if (v & ~1) in syms: return syms[v & ~1]
        if 0 <= o < len(ro):
            s = ro[o:o+200].split(b'\0')[0]
            if len(s) > 2 and all(32 <= c < 127 or c in (9, 10, 13) for c in s): return repr(s)
            return 'DATA'
        return hex(v)
    f = collections.OrderedDict(); cur = None; base = 0
    for l in subprocess.run([px+'objdump', '-d', '-j', '.text', e], capture_output=True, text=True).stdout.splitlines():
        m = re.match(r'([0-9a-f]+) <(.+)>:', l)
        if m: base = int(m[1], 16); cur = f.setdefault((m[2], sum(1 for k in f if k[0] == m[2])), []); continue
        m = re.match(r'\s*([0-9a-f]+):\t([0-9a-f ]+)\t(.*)', l)
        if m and cur is not None:
            t = re.sub(r'\s*;.*|\s*@.*', '', m[3])
            w = re.match(r'\.word\s+0x([0-9a-f]+)', t)
            if w: t = '.word ' + lit(int(w[1], 16))
            else: t = re.sub(r'\b4a4[0-9a-f]{5} <([^>+]+)(\+0x[0-9a-f]+)?>', lambda q: q[1] + (q[2] or ''), t)
            cur.append(t)
    return f
a, b = load(sys.argv[1]), load(sys.argv[2])
print('only in old:', sorted(k[0] for k in a if k not in b)); print('only in new:', sorted(k[0] for k in b if k not in a))
print('changed:', [(k[0], len(a[k]), len(b[k])) for k in a if k in b and a[k] != b[k]])
print('same:', sum(1 for k in a if k in b and a[k] == b[k]))
import difflib
ign = set(sys.argv[4].split(',')) if len(sys.argv) > 4 else set()
kinds = collections.Counter()
for k in a:
    if k in b and a[k] != b[k] and k[0] not in ign:
        for l in difflib.unified_diff(a[k], b[k], lineterm='', n=0):
            if l[:2] in ('--', '++', '@@'): continue
            kinds[l[0] + ' ' + re.sub(r'0x[0-9a-f]+', 'HEX', l[1:])] += 1
for k, n in kinds.most_common(): print(n, k)
