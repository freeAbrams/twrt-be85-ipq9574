#!/usr/bin/env python3
"""Probe firmware side files for signs of a signature.

For each file given on the command line print: size, md5, first bytes,
byte entropy, whether it is an ELF/MBN, how many DER X.509 certificates
openssl can parse out of it, and whether it carries a PKCS#7/CMS blob.
Usage: python3 -I blob_probe.py FILE [FILE...]
"""
import hashlib
import math
import struct
import subprocess
import sys


def entropy(data):
    if not data:
        return 0.0
    counts = [0] * 256
    for b in data:
        counts[b] += 1
    n = len(data)
    return -sum(c / n * math.log2(c / n) for c in counts if c)


def count_x509(data):
    """Count byte offsets where openssl accepts a DER X.509 certificate."""
    found, i = [], 0
    while True:
        i = data.find(b"\x30\x82", i)
        if i < 0 or i + 4 > len(data):
            return found
        ln = struct.unpack(">H", data[i + 2:i + 4])[0] + 4
        blob = data[i:i + ln]
        # A certificate starts with SEQUENCE { SEQUENCE { [0] version ...
        if len(blob) == ln and blob[4:6] == b"\x30\x82":
            r = subprocess.run(
                ["openssl", "x509", "-inform", "DER", "-noout", "-subject"],
                input=blob, capture_output=True)
            if r.returncode == 0:
                found.append((i, r.stdout.decode(errors="replace").strip()))
                i += ln
                continue
        i += 2


def main():
    for path in sys.argv[1:]:
        data = open(path, "rb").read()
        certs = count_x509(data)
        # OID 1.2.840.113549.1.7.2 (pkcs7-signedData)
        cms = data.find(bytes.fromhex("2a864886f70d010702"))
        print(f"== {path}")
        print(f"   size {len(data)}  md5 {hashlib.md5(data).hexdigest()}")
        print(f"   head {data[:16].hex()}  entropy {entropy(data):.2f} bits/byte")
        print(f"   elf_magic_at {data.find(bytes([0x7f]) + b'ELF')}  "
              f"x509_certs {len(certs)}  cms_signedData_oid_at {cms}")
        for off, subj in certs[:6]:
            print(f"      cert @0x{off:x} {subj[:150]}")


if __name__ == "__main__":
    main()
