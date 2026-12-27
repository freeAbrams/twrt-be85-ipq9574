#!/usr/bin/env python3
"""Measure how many functions defined in a kernel module also appear,
by name, in a set of public source trees.

Usage:
  python3 -I ko_symbol_coverage.py --src DIR [--src DIR ...] \
      [--list-missing N] MODULE.ko [MODULE.ko ...]

A function counts as "found" when its symbol name occurs as an identifier
in any .c/.h file under the given source directories. Compiler-generated
suffixes (.isra.N, .constprop.N, .part.N, .cold) are stripped first.
This is a name match only: it does not prove the source is the same
revision as the binary.
"""
import argparse
import os
import re
import sys

from elftools.elf.elffile import ELFFile
from elftools.elf.sections import SymbolTableSection

IDENT = re.compile(rb"[A-Za-z_][A-Za-z0-9_]{2,}")
SUFFIX = re.compile(r"\.(isra|constprop|part|cold|lto_priv)(\.\d+)?")


def index_sources(dirs, exts=(".c", ".h")):
    idents = set()
    nfiles = 0
    for d in dirs:
        for root, subdirs, files in os.walk(d):
            subdirs[:] = [s for s in subdirs if s != ".git"]
            for f in files:
                if not f.endswith(exts):
                    continue
                try:
                    data = open(os.path.join(root, f), "rb").read()
                except OSError:
                    continue
                nfiles += 1
                idents.update(IDENT.findall(data))
    return idents, nfiles


def module_functions(path):
    funcs = {}
    with open(path, "rb") as fh:
        elf = ELFFile(fh)
        for sec in elf.iter_sections():
            if not isinstance(sec, SymbolTableSection):
                continue
            for sym in sec.iter_symbols():
                if sym["st_info"]["type"] != "STT_FUNC":
                    continue
                if sym["st_shndx"] == "SHN_UNDEF":
                    continue
                name = SUFFIX.sub("", sym.name)
                while SUFFIX.search(name):
                    name = SUFFIX.sub("", name)
                funcs[name] = funcs.get(name, 0) + sym["st_size"]
    return funcs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", action="append", required=True)
    ap.add_argument("--list-missing", type=int, default=0)
    ap.add_argument("modules", nargs="+")
    args = ap.parse_args()

    idents, nfiles = index_sources(args.src)
    c_idents, c_files = index_sources(args.src, exts=(".c",))
    print(f"indexed {nfiles} source files, {len(idents)} identifiers "
          f"({c_files} .c files, {len(c_idents)} identifiers)")
    for mod in args.modules:
        funcs = module_functions(mod)
        total = len(funcs)
        size_total = sum(funcs.values())
        found = {n: s for n, s in funcs.items() if n.encode() in idents}
        size_found = sum(found.values())
        in_c = {n: sz for n, sz in found.items() if n.encode() in c_idents}
        pct_c = 100.0 * len(in_c) / total if total else 0.0
        pct_cs = 100.0 * sum(in_c.values()) / size_total if size_total else 0.0
        pct_n = 100.0 * len(found) / total if total else 0.0
        pct_s = 100.0 * size_found / size_total if size_total else 0.0
        print(f"{os.path.basename(mod)}: functions {total}, found by name "
              f"{len(found)} ({pct_n:.1f}%), code bytes {size_total}, "
              f"in found functions {size_found} ({pct_s:.1f}%); "
              f"name present in a .c file: {len(in_c)} ({pct_c:.1f}% of "
              f"functions, {pct_cs:.1f}% of code bytes)")
        if args.list_missing:
            missing = sorted(((s, n) for n, s in funcs.items() if n not in found),
                             reverse=True)[:args.list_missing]
            for s, n in missing:
                print(f"    missing {s:7d} {n}")


if __name__ == "__main__":
    sys.exit(main())
