#!/usr/bin/env python3
"""List the IEs of an ath12k firmware-2.bin container and hash each image.

Format taken from drivers/net/wireless/ath/ath12k/fw.c (v6.12):
magic "QCOM-ATH12K-FW\\0" padded to 4 bytes, then IEs of
{le32 id, le32 len, data padded to 4 bytes}.
Usage: python3 -I ath12k_fw2_split.py CONTAINER [REFERENCE_FILE...]
Each REFERENCE_FILE is hashed too so the md5 values can be compared.
"""
import hashlib
import struct
import sys

MAGIC = b"QCOM-ATH12K-FW\x00"
IE_NAMES = {0: "TIMESTAMP", 1: "FEATURES", 2: "AMSS_IMAGE", 3: "M3_IMAGE",
            4: "AMSS_DUALMAC_IMAGE"}


def main():
    data = open(sys.argv[1], "rb").read()
    if not data.startswith(MAGIC):
        sys.exit("bad magic")
    off = (len(MAGIC) + 3) & ~3
    while off + 8 <= len(data):
        ie_id, ie_len = struct.unpack_from("<II", data, off)
        off += 8
        body = data[off:off + ie_len]
        if len(body) != ie_len:
            sys.exit(f"truncated IE {ie_id}")
        name = IE_NAMES.get(ie_id, f"UNKNOWN_{ie_id}")
        if ie_id in (0, 1):
            print(f"IE {ie_id} {name}: len {ie_len} data {body.hex()}")
        else:
            print(f"IE {ie_id} {name}: len {ie_len} md5 {hashlib.md5(body).hexdigest()}")
        off += (ie_len + 3) & ~3
    for ref in sys.argv[2:]:
        d = open(ref, "rb").read()
        print(f"REF {ref}: len {len(d)} md5 {hashlib.md5(d).hexdigest()}")


if __name__ == "__main__":
    main()
