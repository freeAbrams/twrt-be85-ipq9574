#!/usr/bin/env python3
"""List embedded ELF images in a Qualcomm MBN/ELF blob, extract the cert chain
from each image's hash segment and compare cert hashes with a given OEM PK hash."""
import hashlib, struct, subprocess, sys, tempfile, os

def elf_images(data):
    off = 0
    while True:
        i = data.find(b"\x7fELF\x01\x01\x01", off)
        if i < 0:
            return
        yield i
        off = i + 4

def phdrs(data, base):
    e_phoff, = struct.unpack_from("<I", data, base + 28)
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, base + 42)
    for n in range(e_phnum):
        p = struct.unpack_from("<8I", data, base + e_phoff + n * e_phentsize)
        yield dict(type=p[0], off=p[1], vaddr=p[2], filesz=p[4], flags=p[6])

def der_certs(seg):
    out, i = [], 0
    while True:
        i = seg.find(b"\x30\x82", i)
        if i < 0 or i + 4 > len(seg):
            return out
        ln = struct.unpack(">H", seg[i+2:i+4])[0] + 4
        blob = seg[i:i+ln]
        with tempfile.NamedTemporaryFile(delete=False) as t:
            t.write(blob)
        r = subprocess.run(["openssl", "x509", "-inform", "DER", "-noout", "-subject", "-issuer"],
                           stdin=open(t.name, "rb"), capture_output=True, text=True)
        os.unlink(t.name)
        if r.returncode == 0:
            out.append((i, blob, r.stdout.strip()))
            i += ln
        else:
            i += 2

def main():
    path, fused_hex = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
    data = open(path, "rb").read()
    fused = bytes.fromhex(fused_hex) if fused_hex else b""
    for base in elf_images(data):
        ph = list(phdrs(data, base))
        if not ph:
            continue
        end = max(p["off"] + p["filesz"] for p in ph)
        hseg = [p for p in ph if ((p["flags"] >> 24) & 7) == 2]
        print(f"== ELF at 0x{base:x}, {len(ph)} phdrs, image size 0x{end:x}, hash segs {len(hseg)}")
        for p in hseg:
            seg = data[base + p["off"]: base + p["off"] + p["filesz"]]
            for (o, blob, subj) in der_certs(seg):
                s256 = hashlib.sha256(blob).digest(); s384 = hashlib.sha384(blob).digest()
                tag = ""
                if fused and (s256 == fused or s256[::-1] == fused):
                    tag = "  <== sha256(cert) MATCHES fused OEM_PK_HASH"
                print(f"   cert @+0x{o:x} len {len(blob)}{tag}")
                for line in subj.splitlines():
                    print("     ", line)
                print("      sha256:", s256.hex())

if __name__ == "__main__":
    main()
