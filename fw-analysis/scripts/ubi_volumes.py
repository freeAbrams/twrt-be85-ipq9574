#!/usr/bin/env python3
"""Extract the volumes of a raw UBI image (an MTD partition dump) into files.

Usage: ubi_volumes.py <ubi_image> <out_dir> [peb_size]

Minimal reader: no CRC checks; for each (volume, LEB) the copy with the
highest sequence number wins. Header layouts follow drivers/mtd/ubi/ubi-media.h.
"""
import os
import struct
import sys

LAYOUT_VOL_ID = 0x7FFFEFFF
VTBL_RECORD_SIZE = 172


def main():
    image, out_dir = sys.argv[1], sys.argv[2]
    peb_size = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x20000
    data = open(image, "rb").read()
    os.makedirs(out_dir, exist_ok=True)

    lebs = {}        # vol_id -> {lnum: (sqnum, payload_offset, data_size, vol_type)}
    data_offset = None
    for peb in range(0, len(data) - peb_size + 1, peb_size):
        if data[peb:peb + 4] != b"UBI#":
            continue
        vid_off, d_off = struct.unpack(">II", data[peb + 16:peb + 24])
        data_offset = d_off
        vid = data[peb + vid_off:peb + vid_off + 64]
        if vid[:4] != b"UBI!":
            continue        # free PEB
        vol_type = vid[5]
        vol_id, lnum = struct.unpack(">II", vid[8:16])
        data_size = struct.unpack(">I", vid[20:24])[0]
        sqnum = struct.unpack(">Q", vid[40:48])[0]
        cur = lebs.setdefault(vol_id, {}).get(lnum)
        if cur is None or sqnum > cur[0]:
            lebs[vol_id][lnum] = (sqnum, peb + d_off, data_size, vol_type)

    if data_offset is None:
        sys.exit("no UBI erase-counter headers found")
    leb_size = peb_size - data_offset

    names = {}
    if LAYOUT_VOL_ID in lebs:
        off = lebs[LAYOUT_VOL_ID][min(lebs[LAYOUT_VOL_ID])][1]
        for i in range(leb_size // VTBL_RECORD_SIZE):
            rec = data[off + i * VTBL_RECORD_SIZE:off + (i + 1) * VTBL_RECORD_SIZE]
            reserved_pebs = struct.unpack(">I", rec[:4])[0]
            name_len = struct.unpack(">H", rec[14:16])[0]
            if reserved_pebs and 0 < name_len <= 127:
                names[i] = rec[16:16 + name_len].decode("ascii", "replace")

    for vol_id in sorted(lebs):
        if vol_id == LAYOUT_VOL_ID:
            continue
        name = names.get(vol_id, "vol%d" % vol_id)
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in name)
        dst = os.path.join(out_dir, "%d_%s.bin" % (vol_id, safe))
        vol = lebs[vol_id]
        with open(dst, "wb") as out:
            for lnum in range(max(vol) + 1):
                if lnum not in vol:
                    out.write(b"\xff" * leb_size)      # unmapped LEB
                    continue
                _, off, data_size, vol_type = vol[lnum]
                size = data_size if vol_type == 2 else leb_size   # 2 = static volume
                out.write(data[off:off + size])
        print("volume %d %-20s lebs=%d -> %s (%d bytes)"
              % (vol_id, name, len(vol), dst, os.path.getsize(dst)))


if __name__ == "__main__":
    main()
