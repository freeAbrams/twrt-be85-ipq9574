#!/usr/bin/env python3
"""tab separated translations or a simple .po file (no contexts, no plurals) -> LuCI .lmo file (format of luci-base/src/lib/lmo.c)"""
import ast, re, struct, sys
M = 0xffffffff
def sfh(d):
    n = len(d); h = n; rem = n & 3; g16 = lambda i: d[i] | d[i + 1] << 8; i = 0
    if n <= 0: return 0
    for _ in range(n >> 2):
        h = (h + g16(i)) & M; t = ((g16(i + 2) << 11) & M) ^ h; h = ((h << 16) & M) ^ t; i += 4; h = (h + (h >> 11)) & M
    s = lambda b: b - 256 if b > 127 else b
    if rem == 3: h = (h + g16(i)) & M; h ^= (h << 16) & M; h ^= (s(d[i + 2]) << 18) & M; h = (h + (h >> 11)) & M
    elif rem == 2: h = (h + g16(i)) & M; h ^= (h << 11) & M; h = (h + (h >> 17)) & M
    elif rem == 1: h = (h + s(d[i])) & M; h ^= (h << 10) & M; h = (h + (h >> 1)) & M
    h ^= (h << 3) & M; h = (h + (h >> 5)) & M; h ^= (h << 4) & M; h = (h + (h >> 17)) & M; h ^= (h << 25) & M; h = (h + (h >> 6)) & M
    return h
def pairs(f):
    t = open(f, encoding='utf-8').read()
    if not f.endswith('.po'):
        for l in t.split('\n'): k, _, v = l.partition('\t'); yield k, v
        return
    if re.search(r'^msg(ctxt|id_plural)', t, re.M): sys.exit(f + ': contexts and plurals are not supported')
    q = r'((?:\s*"(?:[^"\\]|\\.)*")+)'; un = lambda x: ''.join(ast.literal_eval(p) for p in re.findall(r'"(?:[^"\\]|\\.)*"', x))
    for a, b in re.findall(r'^msgid' + q + r'\s*^msgstr' + q, t, re.M): yield un(a), un(b)
data, idx = b'', []
for k, v in pairs(sys.argv[1]):
    if not k or not v: continue
    v = v.encode(); idx.append((sfh(k.encode()), 1, len(data), len(v))); data += v + b'\0' * (-len(v) % 4)
open(sys.argv[2], 'wb').write(data + b''.join(struct.pack('>4I', *e) for e in sorted(idx)) + struct.pack('>I', len(data)))
