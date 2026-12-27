#!/usr/bin/env python3
"""Qualcomm QPIC raw NAND pages, 2048+64, BCH 4-bit (BE85): 4 codewords of 528 bytes =
464 data | 1 bad-block byte | rest of 516 protected bytes | 7 ECC | 4 spare.
Library + CLI:
  verify <driver-layout dump>...          check the ECC of every codeword (2112 bytes per page, 2048 data + 64 OOB)
  tophys <driver-layout dump> <out>       convert to the byte order a programmer sees on the chip
  encode <plain data> <out phys>          build chip-order pages with ECC from plain data (all-0xff pages stay erased)
"""
import sys
import numpy as np
M, T, PRIM = 13, 4, 0x201b
def _gen():
    n = (1 << M) - 1; exp = [1]
    for _ in range(n - 1):
        v = exp[-1] << 1; exp.append(v ^ PRIM if v >> M else v)
    log = {v: i for i, v in enumerate(exp)}; g = [1]; seen = set()
    for i in range(1, 2 * T, 2):
        c = i
        if c in seen: continue
        while c not in seen:
            seen.add(c); r = exp[c]                     # multiply g by (x + a^c)
            g = [(0 if k == 0 else g[k-1]) ^ (0 if k == len(g) or not g[k] else exp[(log[g[k]] + c) % n]) for k in range(len(g) + 1)]
            c = 2 * c % n
    assert all(v in (0, 1) for v in g) and len(g) == M * T + 1
    return sum(v << k for k, v in enumerate(g))
DEG = M * T; G = _gen(); MASK = (1 << DEG) - 1
def _tab():
    t = np.zeros(256, np.uint64)
    for b in range(256):
        r = b << (DEG - 8)
        for _ in range(8): r = ((r << 1) ^ (G if r >> (DEG - 1) & 1 else 0)) & MASK
        t[b] = r
    return t
TAB = _tab()
def ecc(cw):
    """cw: uint8 array (N, 516) -> (N, 7) ECC bytes"""
    r = np.zeros(len(cw), np.uint64); m = np.uint64(MASK)
    for i in range(cw.shape[1]):
        idx = ((r >> np.uint64(DEG - 8)) ^ cw[:, i]) & np.uint64(255)
        r = ((r << np.uint64(8)) & m) ^ TAB[idx.astype(np.intp)]
    r = r << np.uint64(4)
    return np.stack([(r >> np.uint64(48 - 8*k)) & np.uint64(255) for k in range(7)], 1).astype(np.uint8)
def tophys(pages):
    """driver layout (N, 2112) -> chip order (N, 4, 528)"""
    out = np.empty((len(pages), 4, 528), np.uint8); d = o = 0
    for c in range(4):
        n = 516 if c < 3 else 500; q = pages[:, 2048 + o:2048 + o + 528 - n]
        out[:, c, :464] = pages[:, d:d+464]; out[:, c, 464] = q[:, 0]
        out[:, c, 465:465 + n - 464] = pages[:, d+464:d+n]; out[:, c, 465 + n - 464:] = q[:, 1:]
        d += n; o += 528 - n
    return out
def protected(ph): return np.concatenate([ph[:, :, :464], ph[:, :, 465:517]], 2)
def encode(data):
    """plain data (N, 2048) -> chip order (N, 4, 528) with ECC"""
    pg = np.full((len(data), 2112), 255, np.uint8); pg[:, :2048] = data; ph = tophys(pg); used = (data != 255).any(1)
    pr = protected(ph)
    for c in range(4): ph[used, c, 517:524] = ecc(pr[used, c])
    return ph
def load(p, w=2112): return np.fromfile(p, np.uint8).reshape(-1, w)
if __name__ == '__main__':
    a = sys.argv
    if a[1] == 'verify':
        for p in a[2:]:
            ph = tophys(load(p)).reshape(-1, 528); blank = (ph == 255).all(1); u = ph[~blank]
            pr = np.concatenate([u[:, :464], u[:, 465:517]], 1); d = np.unpackbits(ecc(pr) ^ u[:, 517:524], axis=1).sum(1)
            print(p, 'codewords', len(ph), 'blank', int(blank.sum()), 'ecc ok', int((d == 0).sum()), 'mismatch', int((d != 0).sum()))
    elif a[1] == 'tophys': tophys(load(a[2])).tofile(a[3])
    elif a[1] == 'encode': encode(load(a[2], 2048)).tofile(a[3])
