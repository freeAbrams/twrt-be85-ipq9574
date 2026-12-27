#!/usr/bin/env python3
"""Symbol closure of the stock kernel modules.

For every .ko under MODDIR: collect undefined symbols, exported symbols
(from the __ksymtab_strings section) and .modinfo fields. Then report, for the
out-of-tree modules, which undefined symbols are not provided by any module
(= must come from vmlinux) and which of those have no EXPORT_SYMBOL in the
given kernel source trees.

Usage: python3 -I ksym_closure.py MODDIR OUTDIR [NAME=KERNEL_SRC ...]
"""
import json
import os
import re
import subprocess
import sys
from collections import defaultdict


def section_bytes(path, name):
    # objcopy を使わず readelf のセクション表から直接読む
    out = subprocess.run(["readelf", "-SW", path], capture_output=True, text=True).stdout
    for line in out.splitlines():
        m = re.match(r"\s*\[\s*\d+\]\s+(\S+)\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)", line)
        if m and m.group(1) == name and m.group(2) != "NOBITS":
            off, size = int(m.group(4), 16), int(m.group(5), 16)
            with open(path, "rb") as f:
                f.seek(off)
                return f.read(size)
    return b""


def undefined(path):
    out = subprocess.run(["nm", "-u", path], capture_output=True, text=True).stdout
    return sorted({l.split()[-1] for l in out.splitlines() if l.strip()})


def modinfo(path):
    info = defaultdict(list)
    for item in section_bytes(path, ".modinfo").split(b"\0"):
        if b"=" in item:
            k, v = item.decode("utf-8", "replace").split("=", 1)
            info[k].append(v)
    return info


def main():
    moddir, outdir = sys.argv[1], sys.argv[2]
    trees = dict(a.split("=", 1) for a in sys.argv[3:])
    os.makedirs(outdir, exist_ok=True)

    mods = {}
    for fn in sorted(os.listdir(moddir)):
        if not fn.endswith(".ko"):
            continue
        p = os.path.join(moddir, fn)
        info = modinfo(p)
        exports = sorted({s.decode() for s in section_bytes(p, "__ksymtab_strings").split(b"\0") if s})
        mods[fn[:-3]] = {
            "size": os.path.getsize(p),
            "intree": "Y" in info.get("intree", []),
            "license": info.get("license", []),
            "vermagic": info.get("vermagic", []),
            "depends": [d for d in ",".join(info.get("depends", [])).split(",") if d],
            "version": info.get("version", []),
            "undef": undefined(p),
            "exports": exports,
        }

    provider = {}
    for name, m in mods.items():
        for s in m["exports"]:
            provider.setdefault(s, name)

    oot = {n: m for n, m in mods.items() if not m["intree"]}
    need_kernel = defaultdict(set)   # symbol -> out-of-tree modules needing it from vmlinux
    need_mod = defaultdict(set)      # (provider module) -> out-of-tree consumers
    for name, m in oot.items():
        for s in m["undef"]:
            if s in provider:
                need_mod[provider[s]].add(name)
            else:
                need_kernel[s].add(name)

    with open(os.path.join(outdir, "modules.json"), "w") as f:
        json.dump(mods, f, indent=1)

    print(f"modules: {len(mods)} total, {len(oot)} out-of-tree, "
          f"{sum(m['size'] for m in oot.values())} bytes out-of-tree")
    print(f"vermagic set: {sorted({v for m in mods.values() for v in m['vermagic']})}")
    print(f"symbols out-of-tree modules need from vmlinux: {len(need_kernel)}")
    intree_providers = sorted(p for p in need_mod if mods[p]["intree"])
    print(f"in-tree modules that out-of-tree modules depend on: {intree_providers}")

    with open(os.path.join(outdir, "oot_need_from_vmlinux.txt"), "w") as f:
        for s in sorted(need_kernel):
            f.write(f"{s}\t{','.join(sorted(need_kernel[s]))}\n")

    # EXPORT_SYMBOL の有無をソースツリーで確認
    pat = re.compile(rb"EXPORT_[A-Z_]*SYMBOL[A-Z_]*\(\s*([A-Za-z0-9_]+)")
    for tname, root in trees.items():
        exported = set()
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if d not in (".git", "Documentation", "tools", "samples")]
            for fn in fns:
                if not fn.endswith((".c", ".h", ".S")):
                    continue
                try:
                    with open(os.path.join(dp, fn), "rb") as fh:
                        data = fh.read()
                except OSError:
                    continue
                if b"EXPORT_" in data:
                    exported.update(m.group(1).decode() for m in pat.finditer(data))
        missing = sorted(s for s in need_kernel if s not in exported)
        print(f"[{tname}] EXPORT_SYMBOL names found: {len(exported)}; "
              f"needed-from-vmlinux symbols with no export in tree: {len(missing)}")
        with open(os.path.join(outdir, f"missing_exports_{tname}.txt"), "w") as f:
            for s in missing:
                f.write(f"{s}\t{','.join(sorted(need_kernel[s]))}\n")


if __name__ == "__main__":
    main()
