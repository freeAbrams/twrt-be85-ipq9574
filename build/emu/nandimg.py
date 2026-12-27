"""Offline edits of a BE85 raw chip image (65536 x 2112): plain data in and out, with ECC, and the U-Boot environment."""
import os, struct, sys, zlib
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(H + '/../..')
sys.path[:0] = [R + '/build/nandraw/pylib', R + '/fw-analysis/scripts']
import numpy as np, qpic_rawnand as q
PG, RAW, BLK = 2048, 2112, 0x20000
SLOT = (0xf00000, 0x3f00000); SLOTSZ = 0x3000000; ENV = 0x980000; ENVSZ = 0x40000
def read(img, off, n):
    with open(img, 'rb') as f: f.seek(off // PG * RAW); r = np.frombuffer(f.read(-(-n // PG) * RAW), np.uint8).reshape(-1, 4, 528)
    p = q.protected(r); return b''.join(p[:, :3].reshape(len(r), -1)[i].tobytes() + p[i, 3, :500].tobytes() for i in range(len(r)))[:n]
def write(img, off, data, size=None):
    """erase [off, off+size) and write data like `mtd write`"""
    size = size or -(-len(data) // BLK) * BLK; assert off % BLK == 0 and size % BLK == 0 and len(data) <= size
    d = np.frombuffer(data.ljust(-(-len(data) // PG) * PG, b'\xff'), np.uint8).reshape(-1, PG)
    raw = q.encode(d).tobytes() if len(d) else b''
    with open(img, 'r+b') as f: f.seek(off // PG * RAW); f.write(raw.ljust(size // PG * RAW, b'\xff'))
def env(img):
    b = read(img, ENV, ENVSZ); assert struct.unpack('<I', b[:4])[0] == zlib.crc32(b[4:]), 'env CRC'
    return dict(x.split(b'=', 1) for x in b[4:].split(b'\0\0')[0].split(b'\0'))
def setenv(img, **kw):
    e = env(img)
    for k, v in kw.items():
        if v is None: e.pop(k.encode(), None)
        else: e[k.encode()] = str(v).encode()
    d = (b'\0'.join(k + b'=' + v for k, v in sorted(e.items())) + b'\0\0').ljust(ENVSZ - 4, b'\0'); write(img, ENV, struct.pack('<I', zlib.crc32(d)) + d)
