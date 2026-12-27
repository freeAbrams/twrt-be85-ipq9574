#!/usr/bin/env python3
"""Match the three calibration blocks in the ART partition against the BDF files.

Usage: python3 -I art_caldata_match.py ART.bin BDF_DIR
"""
import os
import struct
import sys

art = open(sys.argv[1], 'rb').read()
bdf_dir = sys.argv[2]
offsets = [0x58800, 0x8A800, 0xBC800]
bdfs = {}
for name in sorted(os.listdir(bdf_dir)):
    if name.startswith('bdwlan.b'):
        bdfs[name] = open(os.path.join(bdf_dir, name), 'rb').read()

print('BDF files:', {n: len(b) for n, b in bdfs.items()})
for off in offsets:
    blk = art[off:off + 0x2D000]
    head = blk[:16].hex()
    # 先頭付近の 32bit LE 値を候補として表示
    words = struct.unpack('<8I', blk[:32])
    used = len(blk.rstrip(b'\xff').rstrip(b'\x00'))
    print(f'\nART block @0x{off:X}: first16={head} words={[hex(w) for w in words[:4]]} non-padding bytes~{used}')
    for n, b in bdfs.items():
        m = min(len(b), len(blk))
        same = sum(1 for i in range(m) if b[i] == blk[i])
        print(f'   vs {n} (len {len(b)}): identical bytes {same}/{m} = {same / m:.1%}')
