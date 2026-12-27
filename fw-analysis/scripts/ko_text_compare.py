#!/usr/bin/env python3
"""Compare code sections of stock kernel modules with rebuilt ones.

aarch64 .ko files are relocatable objects with RELA relocations, so the bytes
at relocation sites are not patched and the code sections of two builds of the
same source/config/compiler can be compared byte for byte.

Usage: python3 -I ko_text_compare.py STOCK_MODDIR REBUILT_ROOT OUT_TSV
"""
import os
import re
import subprocess
import sys

CODE = (".text", ".init.text", ".exit.text", ".text.unlikely", ".text.startup", ".text.exit")
SEC_RE = re.compile(r"\s*\[\s*\d+\]\s+(\S+)\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)")


def sections(path):
    out = subprocess.run(["readelf", "-SW", path], capture_output=True, text=True).stdout
    secs = {}
    with open(path, "rb") as f:
        for line in out.splitlines():
            m = SEC_RE.match(line)
            if not m or m.group(2) == "NOBITS":
                continue
            name, off, size = m.group(1), int(m.group(4), 16), int(m.group(5), 16)
            if name in CODE or name in (".rodata", ".data", "__ksymtab_strings"):
                f.seek(off)
                secs[name] = f.read(size)
    return secs


def is_intree(path):
    out = subprocess.run(["readelf", "-p", ".modinfo", path], capture_output=True, text=True).stdout
    return "intree=Y" in out


def main():
    stock_dir, rebuilt_root, out_tsv = sys.argv[1:4]
    rebuilt = {}
    for dp, _, fns in os.walk(rebuilt_root):
        for fn in fns:
            if fn.endswith(".ko"):
                rebuilt[fn] = os.path.join(dp, fn)

    rows = []
    for fn in sorted(os.listdir(stock_dir)):
        if not fn.endswith(".ko"):
            continue
        sp = os.path.join(stock_dir, fn)
        if not is_intree(sp):
            continue
        if fn not in rebuilt:
            rows.append((fn, "NOT_BUILT", 0, 0, 0))
            continue
        a, b = sections(sp), sections(rebuilt[fn])
        ta = b"".join(a.get(s, b"") for s in CODE)
        tb = b"".join(b.get(s, b"") for s in CODE)
        if ta == tb:
            status, ndiff = "IDENTICAL", 0
        elif len(ta) == len(tb):
            # 命令語 (4 バイト) 単位で差分を数える
            ndiff = sum(1 for i in range(0, len(ta), 4) if ta[i:i + 4] != tb[i:i + 4])
            status = "SAME_SIZE_DIFF"
        else:
            ndiff = -1
            status = "SIZE_DIFF"
        rows.append((fn, status, len(ta), len(tb), ndiff))

    with open(out_tsv, "w") as f:
        f.write("module\tstatus\tstock_code_bytes\trebuilt_code_bytes\tdiff_insns\n")
        for r in rows:
            f.write("\t".join(str(x) for x in r) + "\n")

    from collections import Counter
    c = Counter(r[1] for r in rows)
    print(f"in-tree stock modules: {len(rows)}")
    for k, v in c.most_common():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
